"""Hourly pipeline: extract from Steam and Twitch, then build and test the dbt models.

Airflow only schedules and supervises here. Each task shells out to the same
commands you would run by hand, so the pipeline code never depends on Airflow.
"""

from datetime import datetime, timedelta
from pathlib import Path

from airflow.providers.standard.operators.bash import BashOperator
from airflow.sdk import DAG

PROJECT_DIR = Path(__file__).resolve().parents[1]
DBT = "uv run --env-file .env dbt {command} --project-dir dbt --profiles-dir dbt"

with DAG(
    dag_id="stream_to_steam_hourly",
    description="Steam players and Twitch viewers, extracted and modelled every hour",
    schedule="0 * * * *",
    start_date=datetime(2026, 11, 1),
    # Both APIs only report "right now", so missed hours cannot be backfilled.
    catchup=False,
    max_active_runs=1,
    default_args={
        "cwd": str(PROJECT_DIR),
        "retries": 2,
        "retry_delay": timedelta(minutes=5),
        "execution_timeout": timedelta(minutes=15),
    },
    tags=["stream_to_steam"],
) as dag:
    extract_steam = BashOperator(
        task_id="extract_steam",
        bash_command="uv run python -m stream_to_steam.extract.steam",
    )

    extract_twitch = BashOperator(
        task_id="extract_twitch",
        bash_command="uv run python -m stream_to_steam.extract.twitch",
    )

    check_freshness = BashOperator(
        task_id="check_source_freshness",
        bash_command=DBT.format(command="source freshness"),
    )

    dbt_build = BashOperator(
        task_id="dbt_build",
        bash_command=DBT.format(command="build"),
    )

    [extract_steam, extract_twitch] >> check_freshness >> dbt_build
