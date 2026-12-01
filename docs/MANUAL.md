# stream_to_steam reference manual

Written 2026-11-12, the day the pipeline first ran unattended. This is the
"I haven't touched this in months, how does it work again?" document. The
[README](../README.md) is the short public overview; this is the full
operating manual, with the real names, paths and commands for this setup.

**Contents**

1. [What this project is](#1-what-this-project-is)
2. [The big picture](#2-the-big-picture)
3. [Where everything lives](#3-where-everything-lives)
4. [Accounts and credentials](#4-accounts-and-credentials)
5. [What happens in one hourly run](#5-what-happens-in-one-hourly-run)
6. [Repo map](#6-repo-map)
7. [The data, layer by layer](#7-the-data-layer-by-layer)
8. [Connecting to the laptop](#8-connecting-to-the-laptop)
9. [Routine health checks](#9-routine-health-checks)
10. [Command reference](#10-command-reference)
11. [Troubleshooting by symptom](#11-troubleshooting-by-symptom)
12. [Making changes](#12-making-changes)
13. [Costs and growth](#13-costs-and-growth)
14. [Rebuilding from scratch](#14-rebuilding-from-scratch)
15. [Known limitations and open work](#15-known-limitations-and-open-work)
16. [Glossary](#16-glossary)
17. [The dashboard](#17-the-dashboard)

---

## 1. What this project is

An hourly batch pipeline that records, for the same ten games, how many
people are **playing on Steam** and how many are **watching on Twitch**. The
question behind it: when a game gets attention on Twitch, do Steam player
numbers follow?

Neither Steam nor Twitch offers history for these numbers. They only report
"right now". So the value of the project is the history it accumulates, and
**any hour the pipeline does not run is lost for good**. That fact drives
most of the design: run unattended, retry on failure, make gaps visible.

## 2. The big picture

```mermaid
flowchart LR
    subgraph Sources
        S[Steam Web API<br/>player counts]
        T[Twitch API<br/>live streams]
    end

    subgraph Laptop["Ubuntu laptop (runs every hour)"]
        A[Airflow<br/>scheduler]
        E1[extract/steam.py]
        E2[extract/twitch.py]
        D[dbt build]
    end

    subgraph GCP["Google Cloud project stream-to-steam-0802"]
        B[(Bucket<br/>raw JSON files)]
        X[External tables<br/>stream_to_steam_raw]
        M[Models<br/>stream_to_steam]
    end

    S --> E1
    T --> E2
    A -. starts .-> E1
    A -. starts .-> E2
    A -. starts .-> D
    E1 --> B
    E2 --> B
    B --> X
    X --> M
    D -. runs SQL in .-> M
```

In words:

1. **Airflow** on the Ubuntu laptop wakes up at the top of every hour.
2. Two **Python extractors** call the Steam and Twitch APIs and save the
   answers as JSON files, first on the laptop's disk, then in a **Cloud
   Storage bucket**.
3. **BigQuery external tables** read those bucket files directly. There is no
   separate "load" step.
4. **dbt** runs SQL inside BigQuery that cleans the raw data and produces one
   final table, `fct_game_popularity_hourly`, with one row per game per hour.
5. dbt also **tests** the result on every run.

The Mac is only used for writing code. The laptop does the hourly work. The
data lives in Google Cloud and survives either machine dying.

## 3. Where everything lives

### Your Mac (development only)

| What | Where |
|---|---|
| Repo | `~/Documents/GitHub/stream_to_steam` |
| Secrets file | `.env` in the repo root (ignored by git) |
| Google login for Python and dbt | `~/.config/gcloud/application_default_credentials.json` (your personal Gmail) |
| SSH key used to reach the laptop | `~/.ssh/id_ed25519` |
| Local Airflow state, if you ever run it here | `.airflow/` in the repo (ignored by git) |
| Raw files from local test runs | `data/raw/` in the repo (ignored by git) |

### Ubuntu laptop (production)

| What | Value |
|---|---|
| Machine | HP Omen, Ubuntu 24.04, hostname `nat-OMEN-by-HP-Laptop-15-dc0xxx` |
| Reach it with | `ssh nat@100.99.234.91` (Tailscale must be on) |
| Repo | `~/stream_to_steam` |
| Secrets file | `~/stream_to_steam/.env` |
| Google service account key | `~/.config/stream_to_steam/key.json` |
| GitHub deploy key | `~/.ssh/stream_to_steam_deploy` (wired up in `~/.ssh/config`) |
| `uv` | `~/.local/bin/uv` |
| Service definition | `~/.config/systemd/user/stream_to_steam_airflow.service` |
| Airflow state (run history, logs, UI password) | `~/stream_to_steam/.airflow/` |
| Task logs | `~/stream_to_steam/.airflow/logs/dag_id=stream_to_steam_hourly/` |
| Raw files (local copies) | `~/stream_to_steam/data/raw/` |
| Airflow web UI | `http://127.0.0.1:8080` on the laptop only |

### Google Cloud

| What | Value |
|---|---|
| Account | Personal Gmail (not the NYU account) |
| Project ID | `stream-to-steam-0802` |
| Region for everything | `us-east1` |
| Bucket | `gs://stream-to-steam-0802-raw` |
| Raw dataset (external tables) | `stream_to_steam_raw` |
| Model dataset (built by dbt) | `stream_to_steam` |
| Service account | `stream-to-steam-pipeline@stream-to-steam-0802.iam.gserviceaccount.com` |
| Web console | https://console.cloud.google.com/?project=stream-to-steam-0802 |

### Elsewhere

| What | Value |
|---|---|
| GitHub repo | https://github.com/natiq0802/stream_to_steam (private as of writing) |
| Deploy keys page | https://github.com/natiq0802/stream_to_steam/settings/keys |
| Twitch developer console | https://dev.twitch.tv/console/apps |

## 4. Accounts and credentials

There are five credentials. None of them is in the repo.

| Credential | What it allows | Where it lives | How to replace it |
|---|---|---|---|
| **Twitch client ID and secret** | Read public Twitch data | `.env` on Mac and laptop | Twitch console → your app → Manage → New Secret. Update `.env` on both machines. |
| **Your Google login** (Mac) | Everything in your Google Cloud account | `~/.config/gcloud/` on the Mac | `gcloud auth application-default login` |
| **Service account key** (laptop) | Only: read and write objects in the one bucket, run BigQuery jobs, edit BigQuery data in the project | `~/.config/stream_to_steam/key.json` on the laptop | See [Rotating the service account key](#rotating-the-service-account-key) |
| **GitHub deploy key** (laptop) | Read-only clone and pull of this one repo | `~/.ssh/stream_to_steam_deploy` on the laptop | Delete it on the GitHub deploy keys page, generate a new one, add it again |
| **Your SSH key** (Mac) | Log in to the laptop as `nat` | `~/.ssh/id_ed25519` on the Mac; public half in the laptop's `~/.ssh/authorized_keys` | `ssh-copy-id -i ~/.ssh/id_ed25519.pub nat@100.99.234.91` |

**Steam needs no key.** Both Steam endpoints this project uses are public.

### What `.env` contains

On the Mac, four lines:

```
TWITCH_CLIENT_ID=...
TWITCH_CLIENT_SECRET=...
GCP_PROJECT_ID=stream-to-steam-0802
GCS_BUCKET=stream-to-steam-0802-raw
```

On the laptop, the same four plus one more that points the Google libraries
at the service account key instead of a personal login:

```
GOOGLE_APPLICATION_CREDENTIALS=/home/nat/.config/stream_to_steam/key.json
```

That one extra line is the entire difference between "runs as you" (Mac) and
"runs as the service account" (laptop).

### Why the laptop uses a service account

The laptop is an always-on machine. If it were compromised while holding
your personal Google login, the attacker would have your whole account. The
service account can only touch this project's bucket and BigQuery data, and
you can revoke it in one command without affecting your own login.

### The service account's permissions

| Role | Granted on | Why |
|---|---|---|
| `roles/storage.objectUser` | The bucket only | Upload raw files; let BigQuery read them back |
| `roles/bigquery.jobUser` | The project | Run queries |
| `roles/bigquery.dataEditor` | The project | Create and replace tables and views |

Check them at any time:

```bash
gcloud projects get-iam-policy stream-to-steam-0802 --flatten="bindings[].members" --filter="bindings.members:stream-to-steam-pipeline" --format="table(bindings.role)"
```

```bash
gcloud storage buckets get-iam-policy gs://stream-to-steam-0802-raw
```

### Rotating the service account key

Do this if the laptop is lost, sold, or you suspect the key leaked. All
commands run on the Mac.

List existing keys and note the old key's ID:

```bash
gcloud iam service-accounts keys list --iam-account stream-to-steam-pipeline@stream-to-steam-0802.iam.gserviceaccount.com
```

Create a new key and copy it to the laptop, overwriting the old file:

```bash
gcloud iam service-accounts keys create ~/stream-to-steam-pipeline-key.json --iam-account stream-to-steam-pipeline@stream-to-steam-0802.iam.gserviceaccount.com
```

```bash
scp ~/stream-to-steam-pipeline-key.json nat@100.99.234.91:~/.config/stream_to_steam/key.json
```

Delete the old key in Google Cloud, then the copy on the Mac:

```bash
gcloud iam service-accounts keys delete <OLD_KEY_ID> --iam-account stream-to-steam-pipeline@stream-to-steam-0802.iam.gserviceaccount.com
```

```bash
rm ~/stream-to-steam-pipeline-key.json
```

No restart is needed. The next hourly run reads the new file.

## 5. What happens in one hourly run

The schedule is `0 * * * *`: minute zero of every hour, in UTC. Airflow runs
the `stream_to_steam_hourly` DAG, defined in
[`dags/stream_to_steam_hourly.py`](../dags/stream_to_steam_hourly.py). It has
four tasks:

```
extract_steam  ─┐
                ├─► check_source_freshness ─► dbt_build
extract_twitch ─┘
```

A whole run takes about one to two minutes.

### Task 1: `extract_steam` (about 5 seconds)

Runs `uv run python -m stream_to_steam.extract.steam`.

1. Reads the list of games from `dbt/seeds/tracked_games.csv`.
2. For each game, asks Steam "how many players right now?".
3. Validates each answer with pydantic: there must be a player count and it
   must not be negative.
4. Writes one JSON Lines file with ten records to
   `data/raw/steam/player_counts/date=YYYY-MM-DD/<timestamp>.jsonl`.
5. Uploads that file to the bucket at the same relative path.

If one game fails, it is skipped with a warning in the log. The task only
fails if **every** game fails.

### Task 2: `extract_twitch` (about 10 to 40 seconds)

Runs `uv run python -m stream_to_steam.extract.twitch`.

1. Trades the client ID and secret from `.env` for a short-lived access
   token. A new token is fetched on every run, so there is nothing to refresh.
2. For each game, pages through its live streams, 100 at a time, most-watched
   first. Twitch has no "viewers per game" endpoint, so this is the only way.
3. Stops after 10 pages per game (`MAX_PAGES` in `twitch.py`). At that depth
   the streams have one or two viewers each, so what is cut off is well under
   1% of a game's audience. Games that hit the cap are logged as truncated.
4. Validates each stream and keeps only the fields listed in
   [section 7](#raw-files). Titles, tags and thumbnails are dropped.
5. Drops duplicates. Rankings shift while paging, so the same stream can
   appear on two pages.
6. Writes one file with roughly 5,000 records (about 1.2 MB) to
   `data/raw/twitch/streams/date=YYYY-MM-DD/<timestamp>.jsonl` and uploads it.

### Task 3: `check_source_freshness`

Runs `dbt source freshness`. It asks BigQuery for the newest `fetched_at` in
each raw table (looking only in today's and yesterday's files) and compares
it to now:

- older than 3 hours: warning
- older than 12 hours: error, the task fails and `dbt_build` does not run

Right after two successful extracts this always passes. Its purpose is to
catch the case where extracts "succeed" but nothing actually arrives in the
bucket.

### Task 4: `dbt_build` (about 30 to 60 seconds)

Runs `dbt build`, which does three things in dependency order:

1. Reloads the seed (`tracked_games.csv`) into BigQuery.
2. Recreates the four views.
3. Updates the final table **incrementally**: it reads only today's and
   yesterday's raw files, works out those hours, and merges them into the
   table. Hours already there are replaced; older hours are left untouched.
4. Runs 18 data tests. A failing test fails the task.

Reading only recent days is what keeps the cost of a run flat however much
history has accumulated. See [section 13](#13-costs-and-growth).

### Retry and failure behaviour

| Setting | Value | Meaning |
|---|---|---|
| `retries` | 2 | A failed task is tried twice more |
| `retry_delay` | 5 minutes | Wait between attempts |
| `execution_timeout` | 15 minutes | A hung task is killed |
| `catchup` | off | Missed hours are not re-run later; the APIs cannot answer for the past |
| `max_active_runs` | 1 | Runs never overlap |

If `extract_twitch` fails all three attempts, the run fails and `dbt_build`
is skipped for that hour. The Steam file for that hour is still in the
bucket, so the next successful run picks it up: the final table will show
that hour with Steam numbers and empty Twitch columns.

### Why the tasks are shell commands

Each task just runs the command you would type by hand. Nothing in `src/`
or `dbt/` imports Airflow. That means every piece can be run and debugged
on its own, and Airflow could be swapped for something else without
touching the pipeline code.

## 6. Repo map

```
stream_to_steam/
├── README.md                      Short public overview
├── pyproject.toml                 Python dependencies and tool settings
├── uv.lock                        Exact dependency versions (commit this)
├── .env                           Secrets (never committed)
├── dags/
│   └── stream_to_steam_hourly.py  The Airflow DAG: four tasks and the schedule
├── src/stream_to_steam/
│   ├── extract/
│   │   ├── common.py              Shared helpers: game list, retrying HTTP
│   │   │                          session, file writer, bucket upload
│   │   ├── steam.py               Steam extractor
│   │   └── twitch.py              Twitch extractor
│   └── load/
│       └── external_tables.py     One-time: creates the BigQuery external tables
├── dbt/
│   ├── dbt_project.yml            dbt settings: which folders are views or tables
│   ├── profiles.yml               How dbt connects to BigQuery (no secrets)
│   ├── seeds/
│   │   ├── tracked_games.csv      THE list of games. Used by Python and dbt
│   │   └── _seeds.yml             Tests on the seed
│   ├── models/
│   │   ├── staging/               One view per raw source: rename and flatten
│   │   ├── intermediate/          One row per game per hour, per source
│   │   └── marts/                 fct_game_popularity_hourly, the final table
│   └── tests/
│       └── assert_no_negative_counts.sql
├── tests/                         Python unit tests (no network needed)
├── scripts/
│   └── airflow_local.sh           Runs Airflow without Docker
├── deploy/
│   └── stream_to_steam_airflow.service   systemd unit used on the laptop
└── docs/
    └── MANUAL.md                  This file
```

Folders that exist on disk but are ignored by git: `.venv/`, `data/`,
`.airflow/`, `dbt/target/`, `dbt/logs/`.

### Why Airflow has its own environment

Airflow's dependencies conflict with dbt's, so they cannot share one Python
environment. `scripts/airflow_local.sh` uses `uv run --no-project --with
apache-airflow==3.4.0` to give Airflow a separate, cached environment on
Python 3.11. The project's own environment (`.venv/`) holds the extractors
and dbt. Airflow tasks cross between the two by shelling out to `uv run`.

## 7. The data, layer by layer

### Raw files

Format: JSON Lines (one JSON object per line). One file per extractor run.
The folder name `date=YYYY-MM-DD` is the UTC date of the run.

**Steam**, `steam/player_counts/date=.../<timestamp>.jsonl`, 10 lines:

```json
{"appid": 730, "fetched_at": "2026-11-12T19:16:45+00:00", "payload": {"response": {"player_count": 952112, "result": 1}}}
```

`payload` is Steam's answer stored untouched.

**Twitch**, `twitch/streams/date=.../<timestamp>.jsonl`, about 5,000 lines:

```json
{"fetched_at": "2026-11-12T19:28:17+00:00", "id": "317253149782", "user_id": "39154778", "user_login": "recrent", "game_id": "32399", "type": "live", "viewer_count": 11431, "language": "ru", "started_at": "2026-11-12T16:07:03Z", "is_mature": false}
```

`id` is the stream's ID, `user_id` and `user_login` identify the streamer,
`game_id` is Twitch's ID for the game.

All timestamps everywhere in this project are **UTC**. The laptop's own
clock is set to New York time, which only affects how `journalctl` prints
times.

### External tables (dataset `stream_to_steam_raw`)

| Table | Reads | Rows |
|---|---|---|
| `steam_player_counts` | `gs://stream-to-steam-0802-raw/steam/player_counts/*` | One per game per run |
| `twitch_streams` | `gs://stream-to-steam-0802-raw/twitch/streams/*` | One per live stream per run |

An external table holds no data. It is a column layout plus a pointer to the
bucket folder, so a newly uploaded file is queryable immediately. Both
tables get an extra `date` column taken from the folder name; filtering on
it makes BigQuery skip the files for other days.

They were created once by `uv run python -m stream_to_steam.load.external_tables`.
Re-running that script is safe and only needed if the column layout changes.

### dbt models (dataset `stream_to_steam`)

| Model | Kind | Grain | What it does |
|---|---|---|---|
| `tracked_games` | seed table | One row per game | The CSV, loaded as a table |
| `stg_steam__player_counts` | view | Game × run | Flattens `payload.response.player_count`; adds `snapshot_hour` |
| `stg_twitch__streams` | view | Stream × run | Renames columns; adds `snapshot_hour` |
| `int_steam__players_hourly` | view | Game × hour | Keeps the latest run in each hour |
| `int_twitch__viewers_hourly` | view | Game × hour | Sums viewers and counts streams, latest run in each hour only |
| `fct_game_popularity_hourly` | incremental table | Game × hour | Joins Steam and Twitch side by side |

`snapshot_hour` is `fetched_at` rounded down to the hour.

**Incremental** means dbt does not rebuild the final table from scratch.
Each run computes only recent hours and merges them in, matching on
`game_hour_id`. The number of days read is `lookback_days` in
`dbt/dbt_project.yml` (1 means today plus yesterday). Reading yesterday as
well means that if `dbt_build` fails for a few hours, the next success fills
in the hours it missed. An outage of `dbt_build` longer than about a day
needs a one-off full rebuild (section 10) to pick up the skipped hours.

The staging and intermediate views carry a `snapshot_date` column, which is
the `date=` folder the record came from. Filtering on it is what lets
BigQuery skip old files. The intermediate views include it in their window
and grouping for that reason; do not remove it.

**"Latest run in each hour"** matters because manual test runs can put two
or three files in the same hour. The intermediate models keep only the most
recent, so extra runs never double-count.

### The final table: `fct_game_popularity_hourly`

| Column | Meaning |
|---|---|
| `game_hour_id` | Primary key: Steam app ID, a dash, and the hour as `YYYYMMDDHH` |
| `steam_appid` | Steam's ID for the game |
| `twitch_game_id` | Twitch's ID for the game |
| `game_name` | Name from the seed |
| `snapshot_hour` | The hour, UTC |
| `steam_players` | Concurrent Steam players. Null if the Steam extract failed that hour |
| `twitch_viewers` | Total viewers across the game's streams. Null if the Twitch extract failed |
| `live_streams` | Number of live streams captured |
| `top_stream_viewers` | Viewers on the single biggest stream |
| `stream_languages` | Number of distinct stream languages |
| `viewers_per_player` | `twitch_viewers / steam_players` |
| `top_stream_share` | `top_stream_viewers / twitch_viewers` |

The Steam and Twitch sides are joined with a full outer join, so an hour is
kept even if only one source succeeded.

**Reading the numbers with care:** Steam only counts people playing through
Steam. Games with large console or other-launcher audiences (Grand Theft
Auto V is the clear case) show far more Twitch viewers than Steam players.
That is a property of the data source, not a bug.

### The data tests

| Test | Fails when |
|---|---|
| `not_null` on IDs, counts, `fetched_at` | A raw record is missing a required value |
| `relationships` to `tracked_games` | Raw data contains a game that is not in the seed |
| `unique` on seed IDs | The same game is listed twice in the CSV |
| `unique` + `not_null` on `game_hour_id` | The final table has two rows for one game-hour |
| `assert_no_negative_counts` | Any count in the final table is below zero |

The tests on the staging views only check today's and yesterday's data (the
`+where` setting under `data_tests` in `dbt_project.yml`). Older data was
tested when it arrived. The tests on the final table check all of it, which
is cheap because that table is small.

## 8. Connecting to the laptop

Turn Tailscale on, then SSH in. No password is needed; the Mac's SSH key is
installed on the laptop.

```bash
tailscale up
```

```bash
ssh nat@100.99.234.91
```

Your `tssh nat@100.99.234.91` shortcut does both, and switches Tailscale off
when you exit.

Everything on the laptop happens in the repo folder:

```bash
cd ~/stream_to_steam
```

### Opening the Airflow web UI from the Mac

The UI only listens on the laptop itself. To see it from the Mac, open an
SSH tunnel and leave that terminal open:

```bash
ssh -L 8080:localhost:8080 nat@100.99.234.91
```

Then browse to http://localhost:8080. The username is `admin`. The password
was generated on first start; print it on the laptop with:

```bash
cat ~/stream_to_steam/.airflow/simple_auth_manager_passwords.json.generated
```

If port 8080 is busy on the Mac, use another local port, for example
`ssh -L 8081:localhost:8080 nat@100.99.234.91` and browse to
http://localhost:8081.

## 9. Routine health checks

### The 30-second check (from the Mac, no SSH needed)

How many hours were collected each day? A full day is 24.

```bash
bq query --use_legacy_sql=false 'select date(snapshot_hour) as day, count(distinct snapshot_hour) as hours from `stream-to-steam-0802.stream_to_steam.fct_game_popularity_hourly` group by 1 order by 1 desc limit 14'
```

When was the last hour collected? It should be the current or previous hour
in UTC.

```bash
bq query --use_legacy_sql=false 'select max(snapshot_hour) as latest_hour, timestamp_diff(current_timestamp(), max(snapshot_hour), minute) as minutes_ago from `stream-to-steam-0802.stream_to_steam.fct_game_popularity_hourly`'
```

### Which hours are missing?

```bash
bq query --use_legacy_sql=false 'with t as (select distinct snapshot_hour from `stream-to-steam-0802.stream_to_steam.fct_game_popularity_hourly`), hours as (select h from unnest(generate_timestamp_array((select min(snapshot_hour) from t), timestamp_trunc(current_timestamp(), hour), interval 1 hour)) as h) select h as missing_hour from hours left join t on t.snapshot_hour = h where t.snapshot_hour is null order by 1'
```

### Hours where one source failed

```bash
bq query --use_legacy_sql=false 'select snapshot_hour, countif(steam_players is null) as games_missing_steam, countif(twitch_viewers is null) as games_missing_twitch from `stream-to-steam-0802.stream_to_steam.fct_game_popularity_hourly` group by 1 having games_missing_steam > 0 or games_missing_twitch > 0 order by 1 desc limit 50'
```

### On the laptop: is the service alive?

```bash
systemctl --user status stream_to_steam_airflow
```

`Active: active (running)` is what you want. Then the recent runs:

```bash
scripts/airflow_local.sh dags list-runs stream_to_steam_hourly | head -30
```

### Monthly: cost and disk

BigQuery data scanned per day over the last week (see
[section 13](#13-costs-and-growth) for what is normal):

```bash
bq query --use_legacy_sql=false 'select date(creation_time) as day, count(*) as jobs, round(sum(total_bytes_billed)/1e9, 2) as gb_billed from `region-us-east1`.INFORMATION_SCHEMA.JOBS_BY_PROJECT where creation_time > timestamp_sub(current_timestamp(), interval 7 day) group by 1 order by 1 desc'
```

Bucket size:

```bash
gcloud storage du -s gs://stream-to-steam-0802-raw
```

Disk used on the laptop (run there):

```bash
du -sh ~/stream_to_steam/data/raw ~/stream_to_steam/.airflow
```

## 10. Command reference

Unless noted, commands run from the repo root, on either machine.

### The service (laptop only)

| Do this | Command |
|---|---|
| Status | `systemctl --user status stream_to_steam_airflow` |
| Stop | `systemctl --user stop stream_to_steam_airflow` |
| Start | `systemctl --user start stream_to_steam_airflow` |
| Restart | `systemctl --user restart stream_to_steam_airflow` |
| Stop it starting at boot | `systemctl --user disable stream_to_steam_airflow` |
| Start at boot again | `systemctl --user enable stream_to_steam_airflow` |
| Live log | `journalctl --user -u stream_to_steam_airflow -f` |
| Last 200 log lines | `journalctl --user -u stream_to_steam_airflow -n 200 --no-pager` |
| Is "run while logged out" on? | `loginctl show-user nat -p Linger` (want `Linger=yes`) |

After editing the service file itself:

```bash
cp deploy/stream_to_steam_airflow.service ~/.config/systemd/user/ && systemctl --user daemon-reload && systemctl --user restart stream_to_steam_airflow
```

### Airflow

`scripts/airflow_local.sh` passes its arguments straight to the `airflow`
command. With no arguments it starts the scheduler and web UI.

| Do this | Command |
|---|---|
| List recent runs | `scripts/airflow_local.sh dags list-runs stream_to_steam_hourly` |
| When is the next run? | `scripts/airflow_local.sh dags next-execution stream_to_steam_hourly` |
| Task results for one run | `scripts/airflow_local.sh tasks states-for-dag-run stream_to_steam_hourly "<run_id>"` |
| Pause the schedule | `scripts/airflow_local.sh dags pause stream_to_steam_hourly` |
| Resume the schedule | `scripts/airflow_local.sh dags unpause stream_to_steam_hourly` |
| Queue an extra run now (needs the service running) | `scripts/airflow_local.sh dags trigger stream_to_steam_hourly` |
| Run the whole pipeline once, in the foreground, without the scheduler | `scripts/airflow_local.sh dags test stream_to_steam_hourly` |
| Is the DAG file broken? | `scripts/airflow_local.sh dags list-import-errors` |

A `run_id` looks like `scheduled__2026-11-12T20:00:00+00:00`; copy it from
`dags list-runs`.

`dags test` prints a long SQLAlchemy/`MissingGreenlet` traceback at the very
end. That is Airflow closing its own database after the run finished. Look
for `DagRun Finished` above it and the exit code; the traceback is noise.

### Task logs (laptop)

Each attempt of each task writes one file:

```
.airflow/logs/dag_id=stream_to_steam_hourly/run_id=<run_id>/task_id=<task>/attempt=<n>.log
```

The five most recent runs:

```bash
ls -dt .airflow/logs/dag_id=stream_to_steam_hourly/run_id=* | head -5
```

Read one task's log from the most recent run (swap the task name):

```bash
cat "$(ls -dt .airflow/logs/dag_id=stream_to_steam_hourly/run_id=* | head -1)/task_id=extract_twitch/attempt=1.log"
```

The same logs are in the web UI: click a run, click a task, open Logs.

### Running the pieces by hand

| Do this | Command |
|---|---|
| Steam extract | `uv run python -m stream_to_steam.extract.steam` |
| Twitch extract | `uv run python -m stream_to_steam.extract.twitch` |
| Build and test all models | `uv run --env-file .env dbt build --project-dir dbt --profiles-dir dbt` |
| Build one model and everything after it | `uv run --env-file .env dbt build --project-dir dbt --profiles-dir dbt --select fct_game_popularity_hourly+` |
| Rebuild the final table from every raw file ever collected | `uv run --env-file .env dbt build --full-refresh --project-dir dbt --profiles-dir dbt --select fct_game_popularity_hourly` |
| Run only the tests | `uv run --env-file .env dbt test --project-dir dbt --profiles-dir dbt` |
| Freshness check | `uv run --env-file .env dbt source freshness --project-dir dbt --profiles-dir dbt` |
| Recreate the external tables | `uv run python -m stream_to_steam.load.external_tables` |
| Python tests | `uv run pytest` |
| Lint | `uv run ruff check .` |
| Format | `uv run ruff format .` |

The full rebuild reads all history once, so its cost grows with the amount
collected (roughly 1 GB of scanning per month of history). Use it after
changing the final table's logic or columns, or after a long `dbt_build`
outage. It is safe to run while the hourly schedule is active.

Running an extractor by hand uploads a real file to the bucket. That is
harmless: the models keep only the latest run per hour.

### Looking at the data

Latest hour, all games:

```bash
bq query --use_legacy_sql=false 'select game_name, steam_players, twitch_viewers, live_streams, round(viewers_per_player, 3) as viewers_per_player from `stream-to-steam-0802.stream_to_steam.fct_game_popularity_hourly` where snapshot_hour = (select max(snapshot_hour) from `stream-to-steam-0802.stream_to_steam.fct_game_popularity_hourly`) order by steam_players desc'
```

Files in the bucket for one day:

```bash
gcloud storage ls -l gs://stream-to-steam-0802-raw/twitch/streams/date=2026-11-12/
```

Raw rows per day (the `date` filter keeps the scan small):

```bash
bq query --use_legacy_sql=false 'select date, count(*) as stream_rows, count(distinct fetched_at) as runs from `stream-to-steam-0802.stream_to_steam_raw.twitch_streams` where date >= date_sub(current_date(), interval 3 day) group by 1 order by 1'
```

Or use the BigQuery page of the web console and browse the two datasets.

## 11. Troubleshooting by symptom

Start with the two questions that locate almost any problem:

1. **Is new data arriving?** Run the "last hour collected" query from
   [section 9](#9-routine-health-checks).
2. **If not, which task failed?** On the laptop, `dags list-runs`, then
   `tasks states-for-dag-run` for a failed run, then read that task's log.

### I can't SSH into the laptop

| Check | Fix |
|---|---|
| Is Tailscale on? `tailscale status` | `tailscale up` |
| Does the laptop appear in `tailscale status` as online? | If offline, the laptop is off, asleep, or lost its network. It needs someone physically there, or the remote GUI. |
| `Permission denied (publickey)` | The Mac's key is no longer on the laptop: `ssh-copy-id -i ~/.ssh/id_ed25519.pub nat@100.99.234.91` (needs the laptop password once) |

The pipeline does not need Tailscale or SSH to run. If you can't connect but
the "last hour collected" query looks current, everything is fine.

### No new hours are appearing

On the laptop:

1. `systemctl --user status stream_to_steam_airflow`
   - `inactive` or `failed`: read `journalctl --user -u stream_to_steam_airflow -n 100 --no-pager`, then `systemctl --user start stream_to_steam_airflow`.
   - `activating (auto-restart)` in a loop: the start command is crashing. The journal shows why. Usual causes are in the next table.
2. `scripts/airflow_local.sh dags list-runs stream_to_steam_hourly | head`
   - No recent runs at all: the DAG is paused. `scripts/airflow_local.sh dags unpause stream_to_steam_hourly`.
   - Recent runs marked `failed`: go to the task-specific sections below.
3. `scripts/airflow_local.sh dags list-import-errors`
   - Anything listed means `dags/stream_to_steam_hourly.py` has a syntax or import error, usually from a recent edit.

### The service won't stay up

| Journal says | Cause | Fix |
|---|---|---|
| `uv: command not found` | `~/.local/bin` missing from the service's PATH, or `uv` was removed | Reinstall `uv`; check the `Environment=PATH=` line in the service file |
| `Database migration required` | Airflow version changed, or `.airflow/` was deleted | `scripts/airflow_local.sh db migrate`, then restart the service |
| `Address already in use` / port 8080 | Something else took the port, or a second Airflow is running | `ss -ltnp \| grep 8080` to find it; stop the other process |
| `No such file or directory: .../scripts/airflow_local.sh` | Repo moved or renamed | The service file assumes `~/stream_to_steam`; move it back or edit the unit |

After a reboot, if the service did not come back: check
`loginctl show-user nat -p Linger`. If it says `no`, run
`loginctl enable-linger` (add `sudo` and your username if it refuses).
The boot path was configured but never tested with a real reboot.

### `extract_twitch` fails

| Log says | Cause | Fix |
|---|---|---|
| `Set TWITCH_CLIENT_ID and TWITCH_CLIENT_SECRET in .env` | `.env` missing or incomplete on that machine | Copy it again: `scp .env nat@100.99.234.91:~/stream_to_steam/.env`, then re-add the `GOOGLE_APPLICATION_CREDENTIALS` line on the laptop |
| `400` or `403` from `id.twitch.tv/oauth2/token` | The client secret was regenerated or the app deleted | Make a new secret in the Twitch console; update `.env` on both machines |
| `401` from `api.twitch.tv` | Token rejected; almost always the same cause as above | Same fix |
| `429` | Rate limited. The session already retries; three failures in a row would be unusual | Wait an hour. If persistent, lower `MAX_PAGES` |
| `ValidationError` naming a field | Twitch changed its response shape | Update the `Stream` model in `twitch.py` to match |
| `Skipping <game>: ...` warnings but the task succeeds | One game failed; the others landed | Read the warning. A permanently failing game probably has a wrong `twitch_game_id` in the seed |

### `extract_steam` fails or skips games

| Log says | Cause | Fix |
|---|---|---|
| `Skipping appid N: ... ValidationError` | Steam returned no player count: the app ID is wrong or the game was delisted | Fix or remove that row in `tracked_games.csv` |
| `No player counts fetched for any tracked game` | Steam's API is down or unreachable | Nothing to do; it retries, and the hour may be lost |
| Connection errors on every task | The laptop has no internet | Check the laptop's network |

### Upload or BigQuery fails with a Google error

| Error | Cause | Fix |
|---|---|---|
| `403 ... does not have storage.objects.create` | Bucket permission missing | Re-run the `add-iam-policy-binding` for `roles/storage.objectUser` (section 14, step 4) |
| `403 ... bigquery.jobs.create` | Project role missing | Re-grant `roles/bigquery.jobUser` |
| `DefaultCredentialsError` or `File ... key.json was not found` (laptop) | Key file missing, or the `GOOGLE_APPLICATION_CREDENTIALS` line is missing from the laptop's `.env` | Restore the key (see rotation in section 4) or the line |
| `invalid_grant` / `Invalid JWT Signature` (laptop) | The service account key was deleted in Google Cloud | Rotate the key (section 4) |
| `Reauthentication failed` / `invalid_grant` (Mac) | Your personal login expired | `gcloud auth login` and `gcloud auth application-default login` |
| `GCS_BUCKET is not set; ... stays local only` warning | `.env` lacks `GCS_BUCKET` | Add it. Files written meanwhile are still on local disk under `data/raw/` and can be uploaded by hand with `gcloud storage cp` |
| `billing account ... disabled` / `accountDisabled` | The Google Cloud billing account lapsed | Fix billing in the console |

### `check_source_freshness` fails

It means the newest raw record is over 12 hours old even though this run's
extracts reported success. Look at whether files are really arriving:

```bash
gcloud storage ls -l gs://stream-to-steam-0802-raw/steam/player_counts/date=$(date -u +%F)/
```

If the files are there, the external tables may be pointing at the wrong
place; re-run `uv run python -m stream_to_steam.load.external_tables`.

### `dbt_build` fails

The task log ends with a summary naming what failed. Common cases:

| Failure | Meaning | Fix |
|---|---|---|
| `relationships_stg_twitch__streams_...` | Raw data has a game ID that is not in the seed. Happens if you removed a game from the CSV but old raw rows remain | Put the game back, or accept that the test needs a filter for retired games |
| `unique_tracked_games_...` | Duplicate row in `tracked_games.csv` | Remove the duplicate |
| `unique_fct_game_popularity_hourly_game_hour_id` | Two rows for one game-hour; a join is fanning out | Usually the seed maps two Steam IDs to one Twitch ID or vice versa |
| `not_null_...` on a raw column | An extractor wrote a record with a missing value, which validation should prevent | Look at the newest raw file for that source |
| `Database Error ... Not found: Table ...stream_to_steam_raw...` | External tables were deleted | Re-run `external_tables` |
| `Env var required but not provided: 'GCP_PROJECT_ID'` | dbt was run without `--env-file .env` | Use the full command from section 10 |
| `Quota exceeded` / `Custom quota exceeded` | The daily query cap was hit (section 13) | Find what scanned so much with the cost query in section 9. Runs resume by themselves the next day |
| Hours missing from the final table although raw files exist | `dbt_build` was failing for more than a day, so those hours fell outside the lookback | Run the full rebuild from section 10 |
| `on_schema_change` / column mismatch errors on the final table | You added or removed a column in the incremental model | Run the full rebuild from section 10 |

To reproduce outside Airflow, run the `dbt build` command from section 10 by
hand in the repo folder.

### The data looks wrong

| Symptom | Likely explanation |
|---|---|
| Twitch viewers much higher than Steam players for one game | That game's players are mostly not on Steam (consoles, other launchers) |
| A game's `twitch_viewers` is null for an hour | The Twitch extract failed that hour, or the game had zero live streams |
| Sudden drop in `live_streams` for a big game to roughly 850 to 950 | It is at the page cap; that is the normal ceiling, not a drop |
| An hour is missing entirely | The laptop was off, offline, or the run failed three times. It cannot be recovered |
| Numbers changed for an hour you already looked at | A later run in the same hour replaced the earlier one (latest wins) |
| Twice as many raw files as expected | Two schedulers are running. Make sure Airflow on the Mac is not running with the DAG switched on |

### I forgot the Airflow UI password

```bash
cat ~/stream_to_steam/.airflow/simple_auth_manager_passwords.json.generated
```

### Resetting Airflow completely (last resort)

This erases run history and logs. It does **not** touch the data in Google
Cloud or the raw files under `data/`.

```bash
systemctl --user stop stream_to_steam_airflow
```

```bash
mv ~/stream_to_steam/.airflow ~/stream_to_steam/.airflow.old
```

```bash
cd ~/stream_to_steam && scripts/airflow_local.sh db migrate
```

```bash
systemctl --user start stream_to_steam_airflow
```

Wait a minute for the DAG to be registered, then switch it on, since a fresh
Airflow starts with it paused:

```bash
scripts/airflow_local.sh dags unpause stream_to_steam_hourly
```

A new UI password is generated. Delete `.airflow.old` once things work.

## 12. Making changes

### The workflow

All edits happen on the Mac. The laptop only ever pulls.

1. **Edit** on the Mac.
2. **Test** on the Mac: `uv run pytest`, `uv run ruff check .`, and if SQL
   changed, the `dbt build` command. These hit the real bucket and BigQuery
   using your personal login.
3. **Commit and push** from the Mac.
4. **Pull on the laptop:**

   ```bash
   ssh nat@100.99.234.91 'cd ~/stream_to_steam && git pull'
   ```

5. **Restart only if needed** (table below).

The laptop's deploy key is read-only, so it can never push. Do not edit
files on the laptop; a local change there will block the next `git pull`.
If that happens, `git status` on the laptop shows what changed, and
`git stash` sets it aside.

### What needs a restart after `git pull`

| You changed | Needed on the laptop |
|---|---|
| Extractor code in `src/` | Nothing. Each task starts a fresh Python process |
| dbt models, tests, or the seed | Nothing. The next run builds them |
| The logic or columns of `fct_game_popularity_hourly` | The full rebuild command (section 10), once, from either machine. Without it only recent hours get the new logic |
| `dags/stream_to_steam_hourly.py` | Nothing. Airflow re-reads DAG files within a minute or so |
| `pyproject.toml` / `uv.lock` | Nothing. `uv run` installs changes on the next task |
| `scripts/airflow_local.sh` | `systemctl --user restart stream_to_steam_airflow` |
| The Airflow version in that script | `scripts/airflow_local.sh db migrate`, then restart |
| `deploy/stream_to_steam_airflow.service` | Copy, `daemon-reload`, restart (command in section 10) |
| `.env` | Not in git. Copy with `scp`; no restart |
| External table columns in `external_tables.py` | Run `uv run python -m stream_to_steam.load.external_tables` once, from either machine |

### Adding a game

The list is `dbt/seeds/tracked_games.csv`, with three columns:
`steam_appid,twitch_game_id,name`.

1. **Find the Steam app ID.** Open the game's Steam store page; the number in
   the URL is it: `store.steampowered.com/app/<appid>/...`. Confirm it
   returns a player count:

   ```bash
   curl -s "https://api.steampowered.com/ISteamUserStats/GetNumberOfCurrentPlayers/v1/?appid=<appid>"
   ```

2. **Find the Twitch game ID.** The name must match Twitch's category name
   exactly, which can differ from Steam's (Counter-Strike 2 is "Counter-Strike"
   on Twitch). Run this from the repo root on the Mac, replacing the name on
   the first line:

   ```bash
   uv run python - "Hades II" <<'EOF'
   import os, sys
   from dotenv import load_dotenv
   from stream_to_steam.extract.common import build_session
   from stream_to_steam.extract.twitch import get_app_token

   load_dotenv(".env")
   cid = os.environ["TWITCH_CLIENT_ID"]
   session = build_session()
   token = get_app_token(session, cid, os.environ["TWITCH_CLIENT_SECRET"])
   resp = session.get(
       "https://api.twitch.tv/helix/games",
       headers={"Client-Id": cid, "Authorization": f"Bearer {token}"},
       params={"name": sys.argv[1]},
       timeout=15,
   )
   for game in resp.json()["data"]:
       print(game["id"], game["name"])
   EOF
   ```

   No output means no category has exactly that name. Look the game up on
   twitch.tv and copy the category name character for character.

3. **Add the row** to the CSV. Names containing a comma need double quotes.
4. **Test:** `uv run pytest`, then run both extractors and `dbt build` by hand.
5. Commit, push, pull on the laptop.

The new game has no history before the hour you add it.

Each extra game adds up to 10 Twitch requests and up to about 1,000 rows per
hour. Twitch allows 800 requests a minute, so there is a lot of headroom,
but storage and BigQuery cost grow in proportion (section 13).

### Removing a game

Deleting its row stops collection, but old raw rows for it will then fail the
`relationships` tests. Either keep the row, or add a column such as `active`
and filter on it in the extractors. The second option is a code change, not
yet built.

### Changing how deep Twitch paging goes

`MAX_PAGES` in `src/stream_to_steam/extract/twitch.py`. Each page is up to
100 streams. Raising it captures more of the tiny-stream tail at the cost of
more requests, bigger files and more BigQuery scanning.

### Changing the schedule

`schedule="0 * * * *"` in the DAG file is a cron expression. `*/30 * * * *`
would be every half hour. Note the models are built around **hours**:
running more often adds files but the final table still keeps one row per
game per hour (the latest run). Finer grain means changing `snapshot_hour`
in the staging models too.

### Changing retry behaviour or timeouts

`default_args` in the DAG file.

### Changing freshness thresholds

`warn_after` and `error_after` in `dbt/models/staging/_sources.yml`.

### Adding a dbt model

Put a `.sql` file in the right folder under `dbt/models/` and refer to other
models with `{{ ref('model_name') }}`. Folder decides the kind: `staging/`
and `intermediate/` are views, `marts/` are tables (set in
`dbt_project.yml`). Add its description and tests to the `.yml` file in the
same folder. `dbt build` picks it up automatically.

### Adding a new raw source

1. Write an extractor in `src/stream_to_steam/extract/` that uses
   `write_records` and `upload_raw_file` from `common.py`.
2. Add its table to `EXTERNAL_TABLES` in `external_tables.py` and run that
   script once.
3. Declare it in `_sources.yml`, add a staging model.
4. Add a task to the DAG.

### Upgrading Airflow

Change the version in `scripts/airflow_local.sh`, then on each machine that
has an `.airflow/` folder:

```bash
scripts/airflow_local.sh db migrate
```

and restart the service on the laptop. Read the Airflow release notes first;
the DAG file imports from `airflow.sdk` and
`airflow.providers.standard.operators.bash`, which is Airflow 3 layout.

### Upgrading Python packages

```bash
uv lock --upgrade
```

then test, commit `uv.lock`, push, pull. The laptop installs the new
versions on its next task.

## 13. Costs and growth

Measured on day one; projections are estimates.

### Storage

| Where | Growth | Limit |
|---|---|---|
| Bucket | About 1.3 MB per run → 31 MB a day → 0.9 GB a month | 5 GB a month free in `us-east1`; about $0.02 per GB a month after |
| Laptop `data/raw/` | Same as the bucket, about 11 GB a year | 272 GB free on the laptop at setup |
| Laptop `.airflow/logs/` | Small; a few MB a month | |
| BigQuery `stream_to_steam` dataset | Tiny: 240 rows a day in the one real table | 10 GB free |

The local files under `data/raw/` on the laptop are redundant once uploaded.
To delete local copies older than 30 days (run on the laptop):

```bash
find ~/stream_to_steam/data/raw -name '*.jsonl' -mtime +30 -delete
```

Check that the bucket has them first. The bucket is the copy that matters.

### BigQuery query cost

BigQuery charges by the amount of data a query reads. The first 1 TB each
month is free; after that it is roughly $6.25 per TB. There is also a
minimum of 10 MB billed for every query that reads anything.

**How it was on day one, and why it was changed.** Originally every hourly
`dbt build` rebuilt the final table from scratch and ran every test against
all raw files ever collected. Each run therefore read a little more than the
last, and the projection was that the free terabyte would run out after
about two weeks. On 2026-11-12 the models were changed so that a run reads
only today's and yesterday's files:

- the final table became incremental (`lookback_days` in `dbt_project.yml`)
- tests on staging views got a recent-days filter (`data_tests` → `+where`)
- the freshness check got a recent-days filter (`_sources.yml`)

That this works was checked directly: a query through the hourly rollup with
a date filter matching no days read 0 bytes.

**What a run costs now.**

- Measured on day one: about 0.27 GB billed per build, across 21 billed
  queries. Nearly all of that is the 10 MB minimum per query.
- Estimated steady state, once two full days of data exist: about 0.5 GB per
  run, so roughly 12 GB a day and 350 GB a month, about a third of the free
  allowance. This is an estimate; confirm it with the cost query in
  [section 9](#monthly-cost-and-disk) after a few days. It should level off,
  not climb.

If it ever needs to go lower: set `lookback_days: 0` (today only, at the
price of losing the catch-up after a failed build), or drop redundant tests.

**Things that would make it climb again:**

- Adding games, or raising `MAX_PAGES`: more rows per day, proportionally more
  scanning.
- A query, model or test that reads a raw table or staging view **without**
  a filter on `date` / `snapshot_date`. That reads all history every time.
- Running `--full-refresh` on a schedule. It is meant as a rare manual step.
- A dashboard that queries the raw or staging layers. Point dashboards at
  `fct_game_popularity_hourly`, which is a small normal table.

### The safety net: a daily query cap

A budget alert only sends an email; it does not stop spending. The one
setting that actually prevents query charges is a **custom quota** on
BigQuery. In the web console: IAM & Admin → Quotas & System Limits → filter
for the BigQuery API quota named "Query usage per day" → edit it to about
30 GB. (The exact menu names may have changed; search the page for "Query
usage per day".)

At 30 GB a day the project cannot read more than about 930 GB in a month,
which is under the free terabyte, so query charges become impossible. Normal
use is about 12 GB a day. If the cap is ever hit, queries fail with a quota
error until the next day, hourly runs fail, and those hours' final-table
rows are filled in by the next successful build. The raw files still land,
because uploads are not queries.

Also keep a budget alert (Billing → Budgets & alerts) at a few dollars, as
an early warning for anything the cap does not cover.

### What could still cost money

Being exact about "free":

- **Bucket storage** passes the 5 GB free allowance after roughly five to six
  months. Beyond that it is about $0.02 per GB a month, so cents.
- **Bucket operations.** Every time BigQuery reads a raw file it counts as a
  read operation on the bucket, and the free allowance for those is limited.
  Whether and how much this bills was not verified; if it does, expect cents
  a month. The budget alert would show it.
- **Queries**, only if the daily cap is not set and something goes wrong.

None of these can produce a large surprise bill once the daily cap is in
place.

### Network

Roughly 2 to 5 MB per run, 1.5 to 3.5 GB a month. Negligible.

### Twitch and Steam

Both APIs are free. Twitch allows 800 requests a minute; a run uses about 60.

## 14. Rebuilding from scratch

If the laptop dies, or you move the pipeline to another Linux machine. The
data in Google Cloud is unaffected; you are only rebuilding the collector.
Expect about half an hour.

**On the new machine:**

1. Install `uv` (needs `curl`), and make sure `git` is installed:

   ```bash
   curl -LsSf https://astral.sh/uv/install.sh | sh
   ```

2. Create a deploy key and print its public half:

   ```bash
   ssh-keygen -t ed25519 -N "" -C "stream_to_steam deploy key" -f ~/.ssh/stream_to_steam_deploy && cat ~/.ssh/stream_to_steam_deploy.pub
   ```

   Paste it at https://github.com/natiq0802/stream_to_steam/settings/keys
   (Add deploy key, leave write access off). Remove the dead machine's key
   there too. If the repo is public by then, skip this and clone over HTTPS.

3. Tell SSH to use that key for GitHub, then clone:

   ```bash
   printf 'Host github.com\n  IdentityFile ~/.ssh/stream_to_steam_deploy\n  IdentitiesOnly yes\n' >> ~/.ssh/config && chmod 600 ~/.ssh/config
   ```

   ```bash
   git clone git@github.com:natiq0802/stream_to_steam.git ~/stream_to_steam
   ```

**On the Mac:**

4. Create a fresh service account key and copy it over (delete the old
   machine's key as in section 4). The service account and its permissions
   already exist. If they were ever deleted, recreate them:

   ```bash
   gcloud iam service-accounts create stream-to-steam-pipeline --project stream-to-steam-0802 --display-name "stream_to_steam pipeline"
   ```

   Wait a minute before the next three; a brand-new account is not
   recognised everywhere immediately, and the bucket command fails with
   "does not exist" if run too soon.

   ```bash
   gcloud storage buckets add-iam-policy-binding gs://stream-to-steam-0802-raw --member serviceAccount:stream-to-steam-pipeline@stream-to-steam-0802.iam.gserviceaccount.com --role roles/storage.objectUser
   ```

   ```bash
   gcloud projects add-iam-policy-binding stream-to-steam-0802 --member serviceAccount:stream-to-steam-pipeline@stream-to-steam-0802.iam.gserviceaccount.com --role roles/bigquery.jobUser
   ```

   ```bash
   gcloud projects add-iam-policy-binding stream-to-steam-0802 --member serviceAccount:stream-to-steam-pipeline@stream-to-steam-0802.iam.gserviceaccount.com --role roles/bigquery.dataEditor
   ```

   Then the key (the folder must exist on the new machine first:
   `mkdir -p ~/.config/stream_to_steam && chmod 700 ~/.config/stream_to_steam`):

   ```bash
   gcloud iam service-accounts keys create ~/stream-to-steam-pipeline-key.json --iam-account stream-to-steam-pipeline@stream-to-steam-0802.iam.gserviceaccount.com
   ```

   ```bash
   scp ~/stream-to-steam-pipeline-key.json <user>@<host>:~/.config/stream_to_steam/key.json && rm ~/stream-to-steam-pipeline-key.json
   ```

5. Copy `.env`:

   ```bash
   scp .env <user>@<host>:~/stream_to_steam/.env
   ```

**Back on the new machine:**

6. Lock down the secrets and add the key path to `.env`:

   ```bash
   chmod 600 ~/.config/stream_to_steam/key.json ~/stream_to_steam/.env && echo "GOOGLE_APPLICATION_CREDENTIALS=$HOME/.config/stream_to_steam/key.json" >> ~/stream_to_steam/.env
   ```

7. Install dependencies and run the whole pipeline once:

   ```bash
   cd ~/stream_to_steam && uv sync && scripts/airflow_local.sh dags test stream_to_steam_hourly
   ```

   Look for `PASS=24` and `DagRun Finished`. The first run downloads Python
   3.11 and Airflow, so it takes a few minutes.

8. Install and start the service, and let it run while logged out:

   ```bash
   mkdir -p ~/.config/systemd/user && cp deploy/stream_to_steam_airflow.service ~/.config/systemd/user/ && systemctl --user daemon-reload && systemctl --user enable --now stream_to_steam_airflow && loginctl enable-linger
   ```

9. After a minute, switch the DAG on:

   ```bash
   scripts/airflow_local.sh dags unpause stream_to_steam_hourly
   ```

10. Confirm with `scripts/airflow_local.sh dags list-runs stream_to_steam_hourly`.

The service file assumes the repo is at `~/stream_to_steam` and `uv` is at
`~/.local/bin/uv`.

### If the Google Cloud side had to be rebuilt

The original one-time setup, for reference:

```bash
gcloud projects create <project-id>
gcloud config set project <project-id>
# link billing in the web console
gcloud services enable storage.googleapis.com bigquery.googleapis.com
gcloud storage buckets create gs://<bucket> --location=us-east1 --uniform-bucket-level-access
bq mk --location=us-east1 --dataset <project-id>:stream_to_steam_raw
gcloud auth application-default login
uv run python -m stream_to_steam.load.external_tables
```

Project IDs allow only lowercase letters, digits and hyphens. BigQuery
dataset names allow underscores and not hyphens. dbt creates the
`stream_to_steam` dataset itself on first build.

### Setting up a second development machine

Clone the repo, `uv sync`, create `.env` with the four values, and run
`gcloud auth login` plus `gcloud auth application-default login` with the
personal Gmail. Do not switch the DAG on there.

## 15. Known limitations and open work

- **A long `dbt_build` outage needs a manual full rebuild.** The incremental
  table only looks back one day. See section 10.
- **Cost protections depend on two console settings** (daily query cap and
  budget alert) that live outside the repo. See section 13.
- **Missed hours are permanent.** No backfill is possible from these APIs.
- **Reboot recovery is untested.** The service is enabled at boot and
  lingering is on, but the laptop has not actually been rebooted since.
- **No alerting.** A failed run is only visible if you look. The freshness
  check and the queries in section 9 are the current safety net.
- **Twitch paging is capped** at 10 pages (1,000 streams) per game. As of
  Dec 1 no hour has hit it, but GTA V, Apex, CS2 and Dota 2 have peaked at
  950–968 streams. The dashboard's health page shows how close each game gets.
  If one reaches the cap, raise `MAX_PAGES` in `extract/twitch.py`.
- **Steam sometimes reports 0 players** for a busy game (seen once: Rust,
  ELDEN RING and GTA V at 13:00 UTC on Nov 28). The rows stay in the table;
  the dashboard treats them as missing and lists them on its health page.
- **Tailscale logins expire.** The laptop dropped off the tailnet around
  Nov 24 while the pipeline kept running. Fix: on the laptop,
  `sudo systemctl restart tailscaled` and `sudo tailscale up`, then disable
  key expiry for it in the Tailscale admin console.
- **Zero streams and a failed extract look the same** in the final table
  (null Twitch columns).
- **Steam counts Steam only.** Console and other-launcher players are invisible.
- **The game mapping is by hand.** Each game's Twitch ID was looked up
  manually and typed into the seed.
- **Local raw files on the laptop are never cleaned up** automatically.
- **Single machine.** If the laptop is down, collection stops.
- **No Docker setup.** Airflow runs directly via `uv`.
- **Not built yet:** Steam price tracking.

## 16. Glossary

| Term | Meaning here |
|---|---|
| **Airflow** | The scheduler. Starts the tasks every hour, retries failures, keeps run history |
| **DAG** | Airflow's word for a pipeline: a set of tasks and the order they run in |
| **Task** | One step of the DAG. Here, each is a shell command |
| **Run / DAG run** | One execution of the whole DAG for one hour |
| **dbt** | The tool that runs the SQL models in dependency order and tests them |
| **Model** | One SQL file that dbt turns into a view or table |
| **Seed** | A CSV that dbt loads into the warehouse as a table |
| **Source** | dbt's name for a raw table it reads but does not build |
| **Staging / intermediate / mart** | The three model layers: clean, reshape, final |
| **Incremental model** | A table dbt updates with only new or recent rows instead of rebuilding it |
| **Full refresh** | Rebuilding an incremental table from all the raw data |
| **Grain** | What one row represents, for example "one game per hour" |
| **Bucket** | A top-level folder in Google Cloud Storage |
| **External table** | A BigQuery table that reads files in a bucket instead of storing data |
| **Dataset** | BigQuery's word for a group of tables |
| **Service account** | A non-human Google identity with narrow permissions |
| **Deploy key** | An SSH key that grants access to one GitHub repo |
| **systemd user service** | A background program Linux keeps running for one user |
| **Lingering** | Letting a user's services run when that user is not logged in |
| **`uv`** | The Python package and environment manager used throughout |
| **JSON Lines** | A text file with one JSON object per line |
| **Tailscale** | The private network that makes the laptop reachable from the Mac |
| **UTC** | The time zone used for every timestamp in the data |

## 17. The dashboard

A Streamlit app that reads `stream_to_steam.fct_game_popularity_hourly` and
nothing else.

### Files

| Path | What it does |
|---|---|
| `dashboard/app.py` | Entry point. Sets up the two pages and the sidebar. |
| `dashboard/data.py` | BigQuery connection, the one query, colors and the chart theme. |
| `dashboard/charts.py` | The line chart with a hover crosshair, used on both pages. |
| `dashboard/ui.py` | Page styling (CSS) and the HTML pieces: intro, game cards with Steam artwork, game banner, pipeline diagram. |
| `dashboard/views/games.py` | "Played vs watched": ratios, scatter, small multiples, one game in detail. |
| `dashboard/views/health.py` | "Pipeline health": freshness, missing hours, Steam glitches, stream cap. |
| `dashboard/requirements.txt` | Pinned packages for Streamlit Community Cloud (it does not use `uv`). |
| `.streamlit/config.toml` | Theme: Steam navy background, Twitch purple accents, square corners, Montserrat headings and Arial body text (Steam's own font, Motiva Sans, is licensed to Valve). Read locally and in the cloud. |
| `.streamlit/secrets.toml` | Local secrets file, if you ever make one. Git ignores it. |

### Why it costs nothing

- `load_hourly()` is cached for one hour and shared by every visitor, so at
  most 24 queries run a day, however many people visit.
- The whole table is a few MB, and each query is billed at the 10 MB minimum:
  about 240 MB a day, well inside the free 1 TB a month.
- `maximum_bytes_billed` makes BigQuery refuse any dashboard query over 100 MB.
- The hosted app uses a service account that can only run queries and read the
  `stream_to_steam` dataset. It cannot write, delete, or read the bucket.

### Run it locally

```bash
uv run --group dashboard --env-file .env streamlit run dashboard/app.py
```

Open http://localhost:8501. Streamlit doesn't always reload `data.py`, `ui.py` or `charts.py` when you edit them: stop it (Ctrl+C) and start it again to see those changes. It uses your own Google login (Application Default
Credentials). If it fails with an auth error, run
`gcloud auth application-default login` as natiq0802@gmail.com.

The first load takes a few seconds while it queries BigQuery. After that,
data is up to an hour old. To force fresh data, open the ⋮ menu and choose
"Clear cache", or restart it.

### One-time setup: a read-only service account

Run these on the Mac, with `gcloud config get account` showing your Gmail:

```bash
gcloud iam service-accounts create stream-to-steam-dashboard --display-name="stream_to_steam dashboard (read-only)"
```

```bash
gcloud projects add-iam-policy-binding stream-to-steam-0802 --member="serviceAccount:stream-to-steam-dashboard@stream-to-steam-0802.iam.gserviceaccount.com" --role="roles/bigquery.jobUser" --condition=None
```

```bash
bq query --use_legacy_sql=false 'GRANT `roles/bigquery.dataViewer` ON SCHEMA `stream-to-steam-0802.stream_to_steam` TO "serviceAccount:stream-to-steam-dashboard@stream-to-steam-0802.iam.gserviceaccount.com"'
```

The first command creates the account. The second lets it run queries, billed
to your project. The third lets it read the `stream_to_steam` dataset only,
not the raw dataset or the bucket.

Then create a key and turn it into the format Streamlit's secrets box expects:

```bash
gcloud iam service-accounts keys create ~/dashboard-key.json --iam-account=stream-to-steam-dashboard@stream-to-steam-0802.iam.gserviceaccount.com
```

```bash
python3 -c 'import json,os;k=json.load(open(os.path.expanduser("~/dashboard-key.json")));print("[gcp_service_account]");[print(f"{n} = {json.dumps(v)}") for n,v in k.items()]' | pbcopy
```

The second command copies the TOML to your clipboard without printing it.

### Deploy to Streamlit Community Cloud

1. Commit and push `dashboard/`, `.streamlit/config.toml` and the other changes.
2. Go to https://share.streamlit.io and sign in with GitHub. Allow it access
   to the `stream_to_steam` repo (private repos work).
3. Choose **Create app**, then **Deploy a public app from GitHub**:
   - Repository: your `stream_to_steam` repo, branch `main`
   - Main file path: `dashboard/app.py`
   - App URL: pick something readable, such as `stream-to-steam`
4. Open **Advanced settings**: choose Python 3.12, paste the clipboard into
   **Secrets**, and save.
5. Click **Deploy**. The first build takes a few minutes.
6. Once it loads, delete the local key: `rm ~/dashboard-key.json`. The only
   copy now lives in Streamlit's secrets.
7. To let recruiters see it without a login, check the app's sharing settings
   and make it public.

Every push to `main` redeploys the app automatically.

### When things go wrong

| Symptom | Likely cause and fix |
|---|---|
| "Access Denied" or 403 in the hosted app | A role is missing. Re-run the two permission commands above. |
| Hosted app shows a `KeyError` for `gcp_service_account` | The secrets weren't saved. Paste them again under the app's **Settings → Secrets**. |
| The app is asleep | Free apps sleep after days without visitors. Click "Yes, get this app back up"; it wakes in under a minute. |
| Health page says "Running late" or "Stale" | The pipeline stopped. Work through section 11, starting with the laptop and section 8. |
| "Query exceeded limit for bytes billed" | The table has outgrown the 100 MB guard (years away). Raise `MAX_BYTES_BILLED` in `dashboard/data.py`. |

### Rotating the key

Create a new key and paste it into the secrets, as in the setup above. Then
list the keys and delete the old one:

```bash
gcloud iam service-accounts keys list --iam-account=stream-to-steam-dashboard@stream-to-steam-0802.iam.gserviceaccount.com
```

```bash
gcloud iam service-accounts keys delete KEY_ID --iam-account=stream-to-steam-dashboard@stream-to-steam-0802.iam.gserviceaccount.com
```
