#!/usr/bin/env bash
# Run Airflow on this machine without Docker.
#
#   scripts/airflow_local.sh                 start the scheduler and web UI (http://localhost:8080)
#   scripts/airflow_local.sh dags test stream_to_steam_hourly    run the pipeline once, right now
#
# Airflow gets its own throwaway Python environment, separate from the
# project's, because its dependencies clash with dbt's. Its state (run history,
# logs, the generated UI password) lives in .airflow/, which git ignores.
set -euo pipefail
cd "$(dirname "$0")/.."

export AIRFLOW_HOME="$PWD/.airflow"
export AIRFLOW__CORE__DAGS_FOLDER="$PWD/dags"
export AIRFLOW__CORE__LOAD_EXAMPLES=False

airflow() {
    uv run --no-project --python 3.11 \
        --with "apache-airflow==3.4.0" \
        --with "apache-airflow-providers-standard" \
        airflow "$@"
}

# First run on this machine: create Airflow's database before anything else.
if [ ! -f "$AIRFLOW_HOME/airflow.db" ]; then
    airflow db migrate
fi

airflow "${@:-standalone}"
