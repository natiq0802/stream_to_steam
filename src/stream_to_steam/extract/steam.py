"""Extract current player counts from the Steam Web API and land them as raw JSON.

One run fetches every game in dbt/seeds/tracked_games.csv and writes a single
JSON Lines file (one record per game) under data/raw/steam/player_counts/.
"""

import logging
from datetime import UTC, datetime
from pathlib import Path

import requests
from pydantic import BaseModel, Field, ValidationError

from stream_to_steam.extract.common import (
    RAW_ROOT,
    build_session,
    load_tracked_games,
    upload_raw_file,
    write_records,
)

log = logging.getLogger(__name__)

PLAYER_COUNT_URL = "https://api.steampowered.com/ISteamUserStats/GetNumberOfCurrentPlayers/v1/"
RAW_DIR = RAW_ROOT / "steam" / "player_counts"


class PlayerCountResponse(BaseModel):
    """The part of Steam's payload we rely on. Validation fails if it changes."""

    player_count: int = Field(ge=0)
    result: int


class PlayerCountPayload(BaseModel):
    response: PlayerCountResponse


def fetch_player_count(session: requests.Session, appid: int, fetched_at: datetime) -> dict:
    """Fetch one game and return a raw record: our metadata plus Steam's untouched payload."""
    resp = session.get(PLAYER_COUNT_URL, params={"appid": appid}, timeout=15)
    resp.raise_for_status()
    payload = resp.json()
    PlayerCountPayload.model_validate(payload)
    return {"appid": appid, "fetched_at": fetched_at.isoformat(), "payload": payload}


def run() -> Path:
    fetched_at = datetime.now(UTC).replace(microsecond=0)
    session = build_session()
    appids = [int(game["steam_appid"]) for game in load_tracked_games()]

    records = []
    for appid in appids:
        try:
            records.append(fetch_player_count(session, appid, fetched_at))
        except (requests.RequestException, ValidationError, ValueError) as exc:
            # One bad game should not sink the whole run.
            log.warning("Skipping appid %s: %s", appid, exc)

    if not records:
        raise RuntimeError("No player counts fetched for any tracked game")

    out_path = write_records(records, fetched_at, RAW_DIR)
    log.info("Wrote %d of %d games to %s", len(records), len(appids), out_path)
    upload_raw_file(out_path)
    return out_path


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    run()
