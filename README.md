# stream_to_steam

An hourly batch pipeline that tracks Twitch viewership and Steam player counts
for the same games, to see whether streams lead to players.

**Live dashboard: https://stream-to-steam.streamlit.app**

## How it works

1. **Extract** (Python): pull Steam player counts and live Twitch streams for
   the games in `dbt/seeds/tracked_games.csv`.
2. **Land**: write each run as a JSON Lines file under `data/raw/` and upload
   it to a Cloud Storage bucket, in `date=YYYY-MM-DD` folders.
3. **Load**: BigQuery external tables read the bucket files directly.
4. **Transform** (dbt): staging views clean each source, intermediate views
   roll them up to one row per game per hour, and
   `fct_game_popularity_hourly` joins the two. That table is incremental:
   each run reads only the last two days of raw files, so the cost of a run
   stays flat as history grows.

5. **Orchestrate** (Airflow): the `stream_to_steam_hourly` DAG runs both
   extractors, checks source freshness, then runs `dbt build`, every hour with
   retries.

## Setup

Requires [uv](https://docs.astral.sh/uv/), the `gcloud` CLI, a Google Cloud
project with a bucket and a `stream_to_steam_raw` BigQuery dataset, and a
Twitch developer app.

Create a `.env` file in the repo root with your own values. Git ignores it.

```
TWITCH_CLIENT_ID=
TWITCH_CLIENT_SECRET=
GCP_PROJECT_ID=
GCS_BUCKET=
```

Then:

```bash
uv sync
gcloud auth application-default login
uv run python -m stream_to_steam.load.external_tables   # one time
```

## Run it by hand

```bash
uv run python -m stream_to_steam.extract.steam
uv run python -m stream_to_steam.extract.twitch
uv run --env-file .env dbt build --project-dir dbt --profiles-dir dbt
```

## Run it on a schedule

```bash
scripts/airflow_local.sh
```

This starts Airflow at http://localhost:8080. The login is `admin`, with the
password in `.airflow/simple_auth_manager_passwords.json.generated`. Switch
the `stream_to_steam_hourly` DAG on in the UI to start hourly runs. Airflow
only runs while this command is running and the machine is awake.

To run the whole pipeline once without the scheduler:

```bash
scripts/airflow_local.sh dags test stream_to_steam_hourly
```

## Dashboard

A Streamlit app in `dashboard/` reads the final table and has two pages:

- **Played vs watched**: Steam players next to Twitch viewers for each game,
  hour by hour, plus a weekly heatmap for any one game.
- **Pipeline health**: freshness, missing or partial hours, Steam glitches,
  and how close each game gets to the Twitch paging cap.

It loads the table at most once an hour, shared by every visitor, so traffic
does not add BigQuery cost. Each query is also refused if it would bill more
than 100 MB.

```bash
uv run --group dashboard --env-file .env streamlit run dashboard/app.py
```

Locally it uses your `gcloud auth application-default login`. When hosted on
Streamlit Community Cloud, it uses a read-only service account whose key is
stored in the app's secrets (see `docs/MANUAL.md`, section 17).

## Checks

```bash
uv run pytest
uv run ruff check .
uv run --env-file .env dbt source freshness --project-dir dbt --profiles-dir dbt
```
