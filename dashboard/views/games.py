"""Game analysis: how much each game is played on Steam versus watched on Twitch."""

import altair as alt
import pandas as pd
import streamlit as st
from charts import hover_line
from ui import credit, game_banner, game_cards, hero, legend_chip, link_chip

from data import (
    INK_SECONDARY,
    NAVY,
    STEAM,
    STEAM_RAMP,
    TWITCH,
    TWITCH_RAMP,
    load_hourly,
    show_chart,
)

WEEKDAYS = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]
# Each measure keeps its source's color everywhere: Steam blue, Twitch purple.
METRICS = {
    "Steam players": ("steam_players", ",.0f", STEAM),
    "Twitch viewers": ("twitch_viewers", ",.0f", TWITCH),
    "Viewers per 100 players": ("viewers_per_100", ",.1f", TWITCH),
}

df, _ = load_hourly()
# Steam occasionally answers 0 players for a busy game (an API glitch, flagged on the
# health page). Treat those hours as missing so they don't drag the charts to zero.
df.loc[df["steam_players"] == 0, "steam_players"] = pd.NA
df["viewers_per_100"] = df["twitch_viewers"] / df["steam_players"] * 100

first_seen = df["local_hour"].min()
hero(
    "Stream to Steam",
    "Who's playing, and who's watching?",
    f"Every hour since {first_seen:%B %-d}, an automated pipeline has recorded how many people "
    "are playing 10 popular games on Steam and how many are watching them live on Twitch. "
    "This page puts the two side by side: which games are watched more than they're played, "
    "how each audience rises and falls through the day, and when each game peaks. "
    "Times are US Eastern.",
    [
        legend_chip(STEAM, "Steam players"),
        legend_chip(TWITCH, "Twitch viewers"),
        link_chip("Built by Natiq Khan ↗", "https://github.com/natiq0802"),
    ],
)

# ---- Filter -----------------------------------------------------------------
first_day, last_day = df["local_hour"].min().date(), df["local_hour"].max().date()
filter_col, _ = st.columns([1, 2])
picked = filter_col.date_input(
    "Date range (US Eastern)",
    value=(first_day, last_day),
    min_value=first_day,
    max_value=last_day,
)
start, end = (picked[0], picked[-1]) if picked else (first_day, last_day)
days = df["local_hour"].dt.date
hourly = df[(days >= start) & (days <= end)].copy()
if hourly.empty:
    st.info("No hours in that range.")
    st.stop()

# ---- Per-game summary ------------------------------------------------------
summary = (
    hourly.groupby("game_name")
    .agg(
        avg_players=("steam_players", "mean"),
        avg_viewers=("twitch_viewers", "mean"),
        peak_players=("steam_players", "max"),
        peak_viewers=("twitch_viewers", "max"),
        avg_streams=("live_streams", "mean"),
        top_stream_share=("top_stream_share", "mean"),
        total_players=("steam_players", "sum"),
        total_viewers=("twitch_viewers", "sum"),
    )
    .reset_index()
)
summary["viewers_per_100"] = summary["total_viewers"] / summary["total_players"] * 100
summary = summary.sort_values("avg_players", ascending=False)
games_by_size = summary["game_name"].tolist()

# ---- Headline numbers: the latest hour vs the same hour a day earlier -------
latest_hour = hourly["snapshot_hour"].max()
latest = hourly[hourly["snapshot_hour"] == latest_hour]
day_before = df[df["snapshot_hour"] == latest_hour - pd.Timedelta(hours=24)]


def total_and_delta(column: str) -> tuple[str, str | None]:
    now = latest[column].sum()
    if day_before.empty:
        return f"{now:,.0f}", None
    change = now / day_before[column].sum() - 1
    return f"{now:,.0f}", f"{change:+.1%} vs 24h earlier"


most_watched = summary.sort_values("viewers_per_100", ascending=False).iloc[0]
players, players_delta = total_and_delta("steam_players")
viewers, viewers_delta = total_and_delta("twitch_viewers")

st.subheader("The 10 games right now")
game_cards(
    [
        {
            "appid": r.steam_appid,
            "name": r.game_name,
            "players": None if pd.isna(r.steam_players) else r.steam_players,
            "viewers": None if pd.isna(r.twitch_viewers) else r.twitch_viewers,
        }
        for r in latest.sort_values("steam_players", ascending=False).itertuples()
    ]
)

k1, k2, k3, k4 = st.columns(4)
k1.metric(
    f"Steam players · {latest['local_hour'].iloc[0]:%b %-d, %-I %p}",
    players,
    players_delta,
    border=True,
)
k2.metric("Twitch viewers · same hour", viewers, viewers_delta, border=True)
k3.metric(
    "Most watched per player",
    f"{most_watched['viewers_per_100']:.0f} per 100",
    most_watched["game_name"],
    delta_color="off",
    delta_arrow="off",
    border=True,
)
k4.metric(
    "Hours of data",
    f"{hourly['snapshot_hour'].nunique():,}",
    f"{start:%b %-d} – {end:%b %-d}",
    delta_color="off",
    delta_arrow="off",
    border=True,
)

# ---- Watch ratio ranking and the played-vs-watched map ---------------------
left, right = st.columns(2)

with left:
    st.subheader("Watched relative to played")
    ratio_order = summary.sort_values("viewers_per_100", ascending=False)["game_name"].tolist()
    bars = alt.Chart(summary).encode(
        y=alt.Y("game_name:N", sort=ratio_order, title=None, axis=alt.Axis(labelLimit=160)),
        x=alt.X(
            "viewers_per_100:Q",
            title="Viewers per 100 players",
            # Leave room past the longest bar for its value label.
            scale=alt.Scale(domain=[0, summary["viewers_per_100"].max() * 1.15], nice=False),
        ),
        tooltip=[
            alt.Tooltip("game_name:N", title="Game"),
            alt.Tooltip("viewers_per_100:Q", title="Viewers per 100 players", format=",.1f"),
            alt.Tooltip("avg_players:Q", title="Avg Steam players", format=",.0f"),
            alt.Tooltip("avg_viewers:Q", title="Avg Twitch viewers", format=",.0f"),
        ],
    )
    labels = bars.mark_text(align="left", dx=4, color=INK_SECONDARY, fontSize=11).encode(
        text=alt.Text("viewers_per_100:Q", format=",.1f")
    )
    show_chart((bars.mark_bar(size=16, color=TWITCH) + labels).properties(height=360))
    st.caption(
        "GTA V's ratio is inflated: many of its players are on Rockstar's own launcher or "
        "consoles, which Steam doesn't count."
    )

with right:
    st.subheader("Average players vs average viewers")
    base = alt.Chart(summary).encode(
        x=alt.X(
            "avg_players:Q",
            title="Avg Steam players (log)",
            scale=alt.Scale(type="log"),
            axis=alt.Axis(format="~s", grid=True, values=[1e4, 3e4, 1e5, 3e5, 1e6]),
        ),
        y=alt.Y(
            "avg_viewers:Q",
            title="Avg Twitch viewers (log)",
            scale=alt.Scale(type="log"),
            axis=alt.Axis(format="~s", values=[1e2, 1e3, 1e4, 1e5]),
        ),
        tooltip=[
            alt.Tooltip("game_name:N", title="Game"),
            alt.Tooltip("avg_players:Q", title="Avg Steam players", format=",.0f"),
            alt.Tooltip("avg_viewers:Q", title="Avg Twitch viewers", format=",.0f"),
            alt.Tooltip("avg_streams:Q", title="Avg live streams", format=",.0f"),
        ],
    )
    dots = base.mark_point(size=110, color=TWITCH, stroke=NAVY, strokeWidth=2, opacity=1)
    # Name each dot. The biggest games crowd the right edge, so their labels go to the
    # left, alternating above and below the dot so neighbours don't collide.
    big = alt.datum.avg_players > 250_000
    names_right = (
        base.transform_filter(~big)
        .mark_text(align="left", dx=9, color=INK_SECONDARY, fontSize=11)
        .encode(text="game_name:N")
    )
    ranked_big = base.transform_filter(big).transform_window(
        size_rank="rank()", sort=[alt.SortField("avg_players", order="descending")]
    )
    left_text = {"align": "right", "dx": -9, "color": INK_SECONDARY, "fontSize": 11}
    names_above = (
        ranked_big.transform_filter("datum.size_rank % 2 == 1")
        .mark_text(dy=-9, **left_text)
        .encode(text="game_name:N")
    )
    names_below = (
        ranked_big.transform_filter("datum.size_rank % 2 == 0")
        .mark_text(dy=11, **left_text)
        .encode(text="game_name:N")
    )
    names_left = names_above + names_below
    show_chart((dots + names_right + names_left).properties(height=360))
    st.caption("Higher up and further left = watched more than its player count suggests.")

# ---- Every game, hour by hour ------------------------------------------------
st.subheader("Every game, hour by hour")
metric_label = (
    st.segmented_control(
        "Measure", list(METRICS), default="Steam players", label_visibility="collapsed"
    )
    or "Steam players"
)
column, fmt, color = METRICS[metric_label]
small_multiples = (
    alt.Chart(hourly)
    .mark_line(strokeWidth=1.5, color=color)
    .encode(
        x=alt.X("local_hour:T", title=None, axis=alt.Axis(format="%b %-d", labelAngle=0)),
        y=alt.Y(f"{column}:Q", title=None, axis=alt.Axis(format="~s")),
        tooltip=[
            alt.Tooltip("game_name:N", title="Game"),
            alt.Tooltip("local_hour:T", title="Hour (ET)", format="%a %b %-d, %-I %p"),
            alt.Tooltip(f"{column}:Q", title=metric_label, format=fmt),
        ],
    )
    .properties(width=170, height=110)
    .facet(facet=alt.Facet("game_name:N", sort=games_by_size, title=None), columns=4)
    .resolve_scale(y="independent")
)
st.altair_chart(small_multiples, theme=None)
st.caption(
    "Each game has its own scale, sorted by average player count, so you can compare shapes."
)

# ---- One game in detail ------------------------------------------------------
st.subheader("One game in detail")
game = st.selectbox("Game", games_by_size, index=0)
one = hourly[hourly["game_name"] == game]
row = summary.set_index("game_name").loc[game]
game_banner(
    one["steam_appid"].iloc[0],
    game,
    f"{row['avg_players']:,.0f} players and {row['avg_viewers']:,.0f} viewers on an average hour",
)
peak_p = one.loc[one["steam_players"].idxmax()]
peak_v = one.loc[one["twitch_viewers"].idxmax()]

m1, m2, m3, m4 = st.columns(4)
m1.metric(
    "Peak Steam players",
    f"{peak_p['steam_players']:,.0f}",
    f"{peak_p['local_hour']:%a %b %-d, %-I %p}",
    delta_color="off",
    delta_arrow="off",
    border=True,
)
m2.metric(
    "Peak Twitch viewers",
    f"{peak_v['twitch_viewers']:,.0f}",
    f"{peak_v['local_hour']:%a %b %-d, %-I %p}",
    delta_color="off",
    delta_arrow="off",
    border=True,
)
m3.metric("Avg live streams", f"{row['avg_streams']:,.0f}", border=True)
m4.metric(
    "Biggest stream's share",
    f"{row['top_stream_share']:.0%}",
    help="On average, the share of this game's Twitch viewers watching its single biggest stream.",
    border=True,
)

hour_tip = alt.Tooltip("local_hour:T", title="Hour (ET)", format="%a %b %-d, %-I %p")
c1, c2 = st.columns(2)
with c1:
    show_chart(
        hover_line(
            one,
            "local_hour",
            "steam_players",
            None,
            [hour_tip, alt.Tooltip("steam_players:Q", title="Steam players", format=",.0f")],
            color=STEAM,
        ).properties(title="Steam players")
    )
with c2:
    show_chart(
        hover_line(
            one,
            "local_hour",
            "twitch_viewers",
            None,
            [
                hour_tip,
                alt.Tooltip("twitch_viewers:Q", title="Twitch viewers", format=",.0f"),
                alt.Tooltip("live_streams:Q", title="Live streams", format=",.0f"),
            ],
            color=TWITCH,
        ).properties(title="Twitch viewers")
    )

# When in the week does this game peak? Average by weekday and hour of day.
heat_metric = (
    st.segmented_control(
        "Heatmap measure", ["Steam players", "Twitch viewers"], default="Steam players"
    )
    or "Steam players"
)
heat_column = METRICS[heat_metric][0]
heat_ramp = STEAM_RAMP if heat_metric == "Steam players" else TWITCH_RAMP
week = (
    one.assign(
        weekday=one["local_hour"].dt.day_of_week.map(dict(enumerate(WEEKDAYS))),
        hour=one["local_hour"].dt.hour,
    )
    .groupby(["weekday", "hour"], as_index=False)[heat_column]
    .mean()
)
heatmap = (
    alt.Chart(week)
    .mark_rect(cornerRadius=2, stroke=NAVY, strokeWidth=2)
    .encode(
        x=alt.X("hour:O", title="Hour of day (ET)", axis=alt.Axis(labelAngle=0)),
        y=alt.Y("weekday:O", sort=WEEKDAYS, title=None),
        color=alt.Color(
            f"{heat_column}:Q",
            title=None,
            scale=alt.Scale(range=heat_ramp),
            legend=alt.Legend(format="~s", orient="right"),
        ),
        tooltip=[
            alt.Tooltip("weekday:O", title="Day"),
            alt.Tooltip("hour:O", title="Hour (ET)"),
            alt.Tooltip(f"{heat_column}:Q", title=f"Average {heat_metric}", format=",.0f"),
        ],
    )
    .properties(height=220, title=f"{game}: average {heat_metric} by day and hour (ET)")
)
show_chart(heatmap)

with st.expander("Table view"):
    st.dataframe(
        summary[
            [
                "game_name",
                "avg_players",
                "peak_players",
                "avg_viewers",
                "peak_viewers",
                "viewers_per_100",
                "avg_streams",
                "top_stream_share",
            ]
        ],
        hide_index=True,
        width="stretch",
        column_config={
            "game_name": "Game",
            "avg_players": st.column_config.NumberColumn("Avg players", format="%,.0f"),
            "peak_players": st.column_config.NumberColumn("Peak players", format="%,.0f"),
            "avg_viewers": st.column_config.NumberColumn("Avg viewers", format="%,.0f"),
            "peak_viewers": st.column_config.NumberColumn("Peak viewers", format="%,.0f"),
            "viewers_per_100": st.column_config.NumberColumn(
                "Viewers / 100 players", format="%.1f"
            ),
            "avg_streams": st.column_config.NumberColumn("Avg live streams", format="%,.0f"),
            "top_stream_share": st.column_config.NumberColumn("Top stream share", format="percent"),
        },
    )

credit()
