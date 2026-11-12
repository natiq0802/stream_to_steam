"""Helpers shared by the Steam and Twitch extractors."""

import csv
import json
import logging
import os
from datetime import datetime
from pathlib import Path

import requests
from dotenv import load_dotenv
from google.cloud import storage
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

log = logging.getLogger(__name__)

REPO_ROOT = Path(__file__).resolve().parents[3]
TRACKED_GAMES_PATH = REPO_ROOT / "dbt" / "seeds" / "tracked_games.csv"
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


def blob_name_for(local_path: Path, raw_root: Path = RAW_ROOT) -> str:
    """The file's name in the bucket: its path under the raw root, e.g. steam/player_counts/..."""
    return local_path.relative_to(raw_root).as_posix()


def upload_raw_file(local_path: Path, raw_root: Path = RAW_ROOT) -> str | None:
    """Copy a landed file to the Cloud Storage bucket, keeping the same folder layout.

    Returns the gs:// address, or None when no bucket is configured (local-only runs).
    """
    load_dotenv(REPO_ROOT / ".env")
    bucket_name = os.environ.get("GCS_BUCKET")
    if not bucket_name:
        log.warning("GCS_BUCKET is not set; %s stays local only", local_path.name)
        return None

    client = storage.Client(project=os.environ.get("GCP_PROJECT_ID"))
    blob = client.bucket(bucket_name).blob(blob_name_for(local_path, raw_root))
    blob.upload_from_filename(str(local_path), content_type="application/x-ndjson")
    uri = f"gs://{bucket_name}/{blob.name}"
    log.info("Uploaded to %s", uri)
    return uri
