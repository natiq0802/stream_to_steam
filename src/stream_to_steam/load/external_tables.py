"""Create BigQuery external tables that read the raw JSON files in the bucket.

An external table stores no data: it is a schema plus a pointer to files in
Cloud Storage, so every new file an extractor uploads is queryable at once
with no load step. Safe to re-run; it replaces the table definitions.
"""

import logging
import os

from dotenv import load_dotenv
from google.cloud import bigquery

from stream_to_steam.extract.common import REPO_ROOT

log = logging.getLogger(__name__)

RAW_DATASET = "stream_to_steam_raw"

# table name -> (folder in the bucket, column definitions)
EXTERNAL_TABLES = {
    "steam_player_counts": (
        "steam/player_counts",
        """
        appid INT64,
        fetched_at TIMESTAMP,
        payload STRUCT<response STRUCT<player_count INT64, result INT64>>
        """,
    ),
    "twitch_streams": (
        "twitch/streams",
        """
        fetched_at TIMESTAMP,
        id STRING,
        user_id STRING,
        user_login STRING,
        game_id STRING,
        type STRING,
        viewer_count INT64,
        language STRING,
        started_at TIMESTAMP,
        is_mature BOOL
        """,
    ),
}


def build_ddl(project: str, bucket: str, table: str, folder: str, columns: str) -> str:
    """The date=YYYY-MM-DD folders become a `date` column BigQuery can prune files by."""
    return f"""
    CREATE OR REPLACE EXTERNAL TABLE `{project}.{RAW_DATASET}.{table}` ({columns})
    WITH PARTITION COLUMNS (date DATE)
    OPTIONS (
        format = 'NEWLINE_DELIMITED_JSON',
        uris = ['gs://{bucket}/{folder}/*.jsonl'],
        hive_partition_uri_prefix = 'gs://{bucket}/{folder}'
    )
    """


def run() -> None:
    load_dotenv(REPO_ROOT / ".env")
    project = os.environ["GCP_PROJECT_ID"]
    bucket = os.environ["GCS_BUCKET"]
    client = bigquery.Client(project=project)
    for table, (folder, columns) in EXTERNAL_TABLES.items():
        client.query(build_ddl(project, bucket, table, folder, columns)).result()
        log.info("Created external table %s.%s over gs://%s/%s", RAW_DATASET, table, bucket, folder)


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    run()
