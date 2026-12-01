"""Pipeline health: is data arriving on time, is every hour complete, and are we near any limit."""

import altair as alt
import pandas as pd
import streamlit as st
from charts import hover_line
from ui import credit, hero, link_chip, pipeline_flow

from data import AXIS, TWITCH, TWITCH_STREAM_CAP, load_hourly, show_chart

# The same thresholds as the dbt source freshness check that gates every run.
WARN_AFTER = pd.Timedelta(hours=3)
ERROR_AFTER = pd.Timedelta(hours=12)

df, loaded_at = load_hourly()
games_tracked = df["game_name"].nunique()

hero(
    "Behind the numbers",
    "Is the pipeline healthy?",
    "The data on the other tab comes from a batch pipeline that runs unattended every hour on a "
    "home Linux server. This page checks its output: is the newest data on time, did every hour "
    "arrive with both sources and all 10 games, and is anything close to a limit? "
    "Hours here are UTC, matching the pipeline.",
    [link_chip("Built by Natiq Khan ↗", "https://github.com/natiq0802")],
)
pipeline_flow(
    [
        ("Steam & Twitch APIs", "source"),
        ("Python extractors", "validate with Pydantic"),
        ("Cloud Storage", "raw JSON, by date"),
        ("BigQuery", "external tables"),
        ("dbt", "models + 18 tests"),
        ("This dashboard", "refreshes hourly"),
    ]
)
st.caption("Apache Airflow runs every step on the hour, and stops the run if source data is stale.")

# ---- Freshness -----------------------------------------------------------------
latest_hour = df["snapshot_hour"].max()

age = loaded_at - latest_hour
age_text = (
    f"{age.total_seconds() / 3600:.1f} hours"
    if age >= pd.Timedelta(hours=2)
    else (f"{age.total_seconds() / 60:.0f} minutes")
)
if age < WARN_AFTER:
    st.success(
        f"**On time.** Newest hour {latest_hour:%b %-d, %H:00} UTC, {age_text} old.",
        icon=":material/check_circle:",
    )
elif age < ERROR_AFTER:
    st.warning(
        f"**Running late.** Newest hour is {age_text} old (warns after 3 hours).",
        icon=":material/warning:",
    )
else:
    st.error(
        f"**Stale.** Newest hour is {age_text} old (errors after 12 hours).",
        icon=":material/error:",
    )

# ---- Completeness --------------------------------------------------------------
all_hours = pd.date_range(df["snapshot_hour"].min(), latest_hour, freq="h")
per_hour = (
    df.groupby("snapshot_hour")
    .agg(steam_games=("steam_players", "count"), twitch_games=("twitch_viewers", "count"))
    .reindex(all_hours, fill_value=0)
)
per_hour.index.name = "snapshot_hour"
missing_hours = per_hour[(per_hour["steam_games"] == 0) & (per_hour["twitch_games"] == 0)]
incomplete = per_hour[
    ((per_hour["steam_games"] < games_tracked) | (per_hour["twitch_games"] < games_tracked))
    & ~per_hour.index.isin(missing_hours.index)
]
complete_share = 1 - (len(missing_hours) + len(incomplete)) / len(all_hours)

c1, c2, c3, c4 = st.columns(4)
c1.metric(
    "Hours collected",
    f"{len(all_hours) - len(missing_hours):,}",
    f"since {all_hours[0]:%b %-d, %H:00} UTC",
    delta_color="off",
    delta_arrow="off",
    border=True,
)
c2.metric(
    "Complete hours",
    f"{complete_share:.1%}",
    f"both sources, all {games_tracked} games",
    delta_color="off",
    delta_arrow="off",
    border=True,
)
c3.metric("Missing hours", f"{len(missing_hours):,}", border=True)
c4.metric("Hours missing a source or game", f"{len(incomplete):,}", border=True)

# Steam sometimes reports 0 players for a game that clearly has thousands: a glitch.
zero_players = df[df["steam_players"] == 0][["utc_hour", "game_name", "twitch_viewers"]]
if len(zero_players):
    st.warning(
        f"**Steam glitch:** {len(zero_players)} game-hours where Steam reported 0 players. "
        "The game pages treat these as missing.",
        icon=":material/warning:",
    )
    st.dataframe(
        zero_players,
        hide_index=True,
        column_config={
            "utc_hour": st.column_config.DatetimeColumn("Hour (UTC)", format="MMM D, HH:00"),
            "game_name": "Game",
            "twitch_viewers": st.column_config.NumberColumn("Twitch viewers that hour"),
        },
    )

if len(missing_hours) or len(incomplete):
    with st.expander("Which hours?"):
        problems = pd.concat(
            [missing_hours.assign(problem="No data"), incomplete.assign(problem="Partial")]
        ).sort_index()
        st.dataframe(problems.reset_index(), hide_index=True, width="stretch")

# ---- Hours per day ---------------------------------------------------------------
st.subheader("Hours collected per day")
daily = (
    per_hour.assign(collected=(per_hour["steam_games"] + per_hour["twitch_games"]) > 0)
    .reset_index()
    .assign(day=lambda d: d["snapshot_hour"].dt.tz_localize(None).dt.normalize())
    .groupby("day", as_index=False)["collected"]
    .sum()
)
bars = (
    alt.Chart(daily)
    .mark_bar(size=14)
    .encode(
        x=alt.X("day:T", title=None, axis=alt.Axis(format="%b %-d", labelAngle=0)),
        y=alt.Y(
            "collected:Q",
            title="Hours",
            scale=alt.Scale(domain=[0, 24]),
            axis=alt.Axis(values=[0, 6, 12, 18, 24]),
        ),
        tooltip=[
            alt.Tooltip("day:T", title="Day (UTC)", format="%a %b %-d"),
            alt.Tooltip("collected:Q", title="Hours collected"),
        ],
    )
)
target = (
    alt.Chart(pd.DataFrame({"y": [24]})).mark_rule(color=AXIS, strokeDash=[4, 4]).encode(y="y:Q")
)
show_chart((target + bars).properties(height=220))
st.caption("24 is a full day. The first day started at 19:00 UTC, and today is still in progress.")

# ---- Volume and limits -------------------------------------------------------------
left, right = st.columns(2)

with left:
    st.subheader("Twitch streams captured per hour")
    volume = df.groupby("utc_hour", as_index=False)["live_streams"].sum()
    show_chart(
        hover_line(
            volume,
            "utc_hour",
            "live_streams",
            "Live streams",
            [
                alt.Tooltip("utc_hour:T", title="Hour (UTC)", format="%a %b %-d, %H:00"),
                alt.Tooltip("live_streams:Q", title="Live streams", format=",.0f"),
            ],
            color=TWITCH,
        )
    )
    st.caption("A sudden drop to zero or a flat line would mean the Twitch extractor broke.")

with right:
    st.subheader("Peak streams vs the 1,000 cap")
    peaks = df.groupby("game_name", as_index=False)["live_streams"].max()
    order = peaks.sort_values("live_streams", ascending=False)["game_name"].tolist()
    peak_bars = (
        alt.Chart(peaks)
        .mark_bar(size=14, color=TWITCH)
        .encode(
            y=alt.Y("game_name:N", sort=order, title=None, axis=alt.Axis(labelLimit=160)),
            x=alt.X(
                "live_streams:Q",
                title="Most live streams in one hour",
                scale=alt.Scale(domain=[0, TWITCH_STREAM_CAP * 1.1]),
            ),
            tooltip=[
                alt.Tooltip("game_name:N", title="Game"),
                alt.Tooltip("live_streams:Q", title="Most streams in an hour", format=",.0f"),
            ],
        )
    )
    cap = alt.Chart(pd.DataFrame({"x": [TWITCH_STREAM_CAP]}))
    cap_rule = cap.mark_rule(color=AXIS, strokeDash=[4, 4]).encode(x="x:Q")
    show_chart((peak_bars + cap_rule).properties(height=240))
    st.caption(
        "Dashed line: the extractor reads at most 10 pages of 100 streams per game. A game "
        "at the cap would undercount its smallest streams, so this is worth watching."
    )

st.caption(f"Data loaded from BigQuery at {loaded_at:%b %-d, %H:%M} UTC; refreshes hourly.")
credit()
