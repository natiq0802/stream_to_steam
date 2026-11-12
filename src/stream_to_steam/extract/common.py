"""Helpers shared by the Steam and Twitch extractors."""

import csv
import json
from datetime import datetime
from pathlib import Path

import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

REPO_ROOT = Path(__file__).resolve().parents[3]
TRACKED_GAMES_PATH = REPO_ROOT / "config" / "tracked_games.csv"
RAW_ROOT = REPO_ROOT / "data" / "raw"


def load_tracked_games(path: Path = TRACKED_GAMES_PATH) -> list[dict]:
    """Each row maps one game's Steam app ID to its Twitch game ID."""
    with path.open(newline="") as f:
        return list(csv.DictReader(f))


def build_session() -> requests.Session:
    """A session that retries transient failures (rate limits, server errors)."""
    retry = Retry(total=3, backoff_factor=1, status_forcelist=[429, 500, 502, 503, 504])
    session = requests.Session()
    session.mount("https://", HTTPAdapter(max_retries=retry))
    return session


def write_records(records: list[dict], fetched_at: datetime, raw_dir: Path) -> Path:
    """Write one JSON Lines file per run, partitioned by date."""
    out_dir = raw_dir / f"date={fetched_at:%Y-%m-%d}"
    out_dir.mkdir(parents=True, exist_ok=True)
    out_path = out_dir / f"{fetched_at:%Y%m%dT%H%M%SZ}.jsonl"
    with out_path.open("w") as f:
        for record in records:
            f.write(json.dumps(record) + "\n")
    return out_path
