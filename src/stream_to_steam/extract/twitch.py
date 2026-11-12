"""Extract live streams per game from the Twitch API and land them as raw JSON.

Twitch has no "viewers per game" endpoint, so one run pages through the live
streams of every game in dbt/seeds/tracked_games.csv (most-watched first) and
writes one record per stream under data/raw/twitch/streams/. Summing viewers
per game happens later, in dbt.
"""

import logging
import os
from datetime import UTC, datetime
from pathlib import Path

import requests
from dotenv import load_dotenv
from pydantic import BaseModel, ConfigDict, Field, ValidationError

from stream_to_steam.extract.common import (
    RAW_ROOT,
    REPO_ROOT,
    build_session,
    load_tracked_games,
    upload_raw_file,
    write_records,
)

log = logging.getLogger(__name__)

TOKEN_URL = "https://id.twitch.tv/oauth2/token"
STREAMS_URL = "https://api.twitch.tv/helix/streams"
RAW_DIR = RAW_ROOT / "twitch" / "streams"
PAGE_SIZE = 100
# Streams come back most-watched first, so the pages past this hold the long
# tail of tiny streams. A game that hits the cap is logged as truncated.
MAX_PAGES = 10


class Stream(BaseModel):
    """The stream fields we keep. Titles, tags and thumbnails are dropped to keep files small."""

    model_config = ConfigDict(extra="ignore")

    id: str
    user_id: str
    user_login: str
    game_id: str
    type: str
    viewer_count: int = Field(ge=0)
    language: str
    started_at: str
    is_mature: bool


def get_app_token(session: requests.Session, client_id: str, client_secret: str) -> str:
    """Trade the app's ID and secret for a short-lived access token."""
    resp = session.post(
        TOKEN_URL,
        data={
            "client_id": client_id,
            "client_secret": client_secret,
            "grant_type": "client_credentials",
        },
        timeout=15,
    )
    resp.raise_for_status()
    return resp.json()["access_token"]


def fetch_streams(
    session: requests.Session,
    headers: dict,
    game_id: str,
    fetched_at: datetime,
    max_pages: int = MAX_PAGES,
) -> tuple[list[dict], bool]:
    """Return one record per live stream of a game, and whether the page cap cut it short."""
    records = []
    seen_ids = set()
    cursor = None
    for _ in range(max_pages):
        params = {"game_id": game_id, "first": PAGE_SIZE}
        if cursor:
            params["after"] = cursor
        resp = session.get(STREAMS_URL, headers=headers, params=params, timeout=15)
        resp.raise_for_status()
        body = resp.json()
        for item in body["data"]:
            stream = Stream.model_validate(item)
            # Rankings shift while we page, so a stream can appear twice.
            if stream.id in seen_ids:
                continue
            seen_ids.add(stream.id)
            records.append({"fetched_at": fetched_at.isoformat(), **stream.model_dump()})
        cursor = body.get("pagination", {}).get("cursor")
        if not cursor:
            return records, False
    return records, True


def run() -> Path:
    load_dotenv(REPO_ROOT / ".env")
    client_id = os.environ.get("TWITCH_CLIENT_ID")
    client_secret = os.environ.get("TWITCH_CLIENT_SECRET")
    if not client_id or not client_secret:
        raise RuntimeError("Set TWITCH_CLIENT_ID and TWITCH_CLIENT_SECRET in .env")

    fetched_at = datetime.now(UTC).replace(microsecond=0)
    session = build_session()
    token = get_app_token(session, client_id, client_secret)
    headers = {"Client-Id": client_id, "Authorization": f"Bearer {token}"}
    games = load_tracked_games()

    records = []
    games_fetched = 0
    for game in games:
        try:
            streams, truncated = fetch_streams(session, headers, game["twitch_game_id"], fetched_at)
        except (requests.RequestException, ValidationError, ValueError, KeyError) as exc:
            # One bad game should not sink the whole run.
            log.warning("Skipping %s: %s", game["name"], exc)
            continue
        games_fetched += 1
        records.extend(streams)
        log.info(
            "%s: %d streams, %d viewers%s",
            game["name"],
            len(streams),
            sum(s["viewer_count"] for s in streams),
            " (truncated at page cap)" if truncated else "",
        )

    if not games_fetched:
        raise RuntimeError("No streams fetched for any tracked game")

    out_path = write_records(records, fetched_at, RAW_DIR)
    log.info(
        "Wrote %d streams for %d of %d games to %s",
        len(records),
        games_fetched,
        len(games),
        out_path,
    )
    upload_raw_file(out_path)
    return out_path


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    run()
