"""Extract current player counts from the Steam Web API and land them as raw JSON.

One run fetches every game in config/tracked_games.csv and writes a single
JSON Lines file (one record per game) under data/raw/steam/player_counts/.
"""

import csv
import json
import logging
from datetime import UTC, datetime
from pathlib import Path

import requests
from pydantic import BaseModel, Field, ValidationError
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

log = logging.getLogger(__name__)

PLAYER_COUNT_URL = "https://api.steampowered.com/ISteamUserStats/GetNumberOfCurrentPlayers/v1/"
REPO_ROOT = Path(__file__).resolve().parents[3]
TRACKED_GAMES_PATH = REPO_ROOT / "config" / "tracked_games.csv"
RAW_DIR = REPO_ROOT / "data" / "raw" / "steam" / "player_counts"


class PlayerCountResponse(BaseModel):
    """The part of Steam's payload we rely on. Validation fails if it changes."""

    player_count: int = Field(ge=0)
    result: int


class PlayerCountPayload(BaseModel):
    response: PlayerCountResponse


def load_tracked_appids(path: Path = TRACKED_GAMES_PATH) -> list[int]:
    with path.open(newline="") as f:
        return [int(row["appid"]) for row in csv.DictReader(f)]


def build_session() -> requests.Session:
    """A session that retries transient failures (rate limits, server errors)."""
    retry = Retry(total=3, backoff_factor=1, status_forcelist=[429, 500, 502, 503, 504])
    session = requests.Session()
    session.mount("https://", HTTPAdapter(max_retries=retry))
    return session


def fetch_player_count(session: requests.Session, appid: int, fetched_at: datetime) -> dict:
    """Fetch one game and return a raw record: our metadata plus Steam's untouched payload."""
    resp = session.get(PLAYER_COUNT_URL, params={"appid": appid}, timeout=15)
    resp.raise_for_status()
    payload = resp.json()
    PlayerCountPayload.model_validate(payload)
    return {"appid": appid, "fetched_at": fetched_at.isoformat(), "payload": payload}


def write_records(records: list[dict], fetched_at: datetime, raw_dir: Path = RAW_DIR) -> Path:
    """Write one JSON Lines file per run, partitioned by date."""
    out_dir = raw_dir / f"date={fetched_at:%Y-%m-%d}"
    out_dir.mkdir(parents=True, exist_ok=True)
    out_path = out_dir / f"{fetched_at:%Y%m%dT%H%M%SZ}.jsonl"
    with out_path.open("w") as f:
        for record in records:
            f.write(json.dumps(record) + "\n")
    return out_path


def run() -> Path:
    fetched_at = datetime.now(UTC).replace(microsecond=0)
    session = build_session()
    appids = load_tracked_appids()

    records = []
    for appid in appids:
        try:
            records.append(fetch_player_count(session, appid, fetched_at))
        except (requests.RequestException, ValidationError, ValueError) as exc:
            # One bad game should not sink the whole run.
            log.warning("Skipping appid %s: %s", appid, exc)

    if not records:
        raise RuntimeError("No player counts fetched for any tracked game")

    out_path = write_records(records, fetched_at)
    log.info("Wrote %d of %d games to %s", len(records), len(appids), out_path)
    return out_path


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    run()
