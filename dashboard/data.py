"""Loads the mart from BigQuery once an hour and shares it across every visitor.

The dashboard reads one table only: fct_game_popularity_hourly (one row per game
per hour). It is small, so we pull all of it and do the slicing in pandas.
That keeps BigQuery usage to at most 24 tiny queries a day, no matter how many
people open the page.
"""

import os

import altair as alt
import pandas as pd
import streamlit as st
from google.cloud import bigquery
from google.oauth2 import service_account
from streamlit.errors import StreamlitSecretNotFoundError

DATASET_TABLE = "stream_to_steam.fct_game_popularity_hourly"
LOCATION = "us-east1"
DISPLAY_TZ = "America/New_York"
MAX_BYTES_BILLED = 100 * 1024**2  # refuse any query that would bill over 100 MB
TWITCH_STREAM_CAP = 1000  # the extractor reads at most 10 pages of 100 streams

QUERY = f"""
select
    game_name,
    steam_appid,
    snapshot_hour,
    steam_players,
    twitch_viewers,
    live_streams,
    top_stream_viewers,
    stream_languages,
    top_stream_share
from `{{project}}.{DATASET_TABLE}`
order by snapshot_hour, game_name
"""

# Colors: Steam's navy for surfaces, Steam blue for Steam data, Twitch purple for
# Twitch data. Both series colors are checked for contrast and color-blind separation
# on the navy background. Text uses ink colors, never series colors.
NAVY = "#1b2838"  # page background (Steam store navy)
NAVY_DARK = "#171a21"  # Steam's header navy
STEAM = "#3d9be9"
TWITCH = "#9146ff"
INK = "#ffffff"
INK_SECONDARY = "#c7d5e0"
INK_MUTED = "#8f98a0"
GRID = "#2a3f54"
AXIS = "#3d5266"
# Sequential ramps for heatmaps: dark (near the background) = low, bright = high.
STEAM_RAMP = ["#1f3550", "#245585", "#3d9be9", "#8cc4f0", "#d6ebfb"]
TWITCH_RAMP = ["#2b2450", "#4f2f99", "#9146ff", "#b98cff", "#e6d6ff"]

STEAM_ART = "https://cdn.cloudflare.steamstatic.com/steam/apps/{appid}/{kind}.jpg"


def game_art(appid: int, kind: str = "header") -> str:
    """Steam's store artwork: "header" (460x215 capsule) or "library_hero" (wide banner)."""
    return STEAM_ART.format(appid=int(appid), kind=kind)


def _service_account_info() -> dict | None:
    """On Streamlit Cloud the key lives in the app's secrets; locally there is none."""
    try:
        return dict(st.secrets["gcp_service_account"])
    except (StreamlitSecretNotFoundError, KeyError):  # local run: no secrets file or key
        return None


@st.cache_resource
def get_client() -> bigquery.Client:
    info = _service_account_info()
    if info:
        creds = service_account.Credentials.from_service_account_info(info)
        return bigquery.Client(project=info["project_id"], credentials=creds, location=LOCATION)
    # Local run: uses your `gcloud auth application-default login` and GCP_PROJECT_ID.
    return bigquery.Client(project=os.environ.get("GCP_PROJECT_ID"), location=LOCATION)


@st.cache_data(ttl="1h", show_spinner="Loading the latest hours from BigQuery…")
def load_hourly() -> tuple[pd.DataFrame, pd.Timestamp]:
    client = get_client()
    job_config = bigquery.QueryJobConfig(maximum_bytes_billed=MAX_BYTES_BILLED)
    df = client.query(QUERY.format(project=client.project), job_config=job_config).to_dataframe()
    df["snapshot_hour"] = pd.to_datetime(df["snapshot_hour"], utc=True)
    # Charts get plain (timezone-free) wall-clock times, so every visitor sees the
    # same hours no matter where their browser is. local_hour is US Eastern.
    df["local_hour"] = df["snapshot_hour"].dt.tz_convert(DISPLAY_TZ).dt.tz_localize(None)
    df["utc_hour"] = df["snapshot_hour"].dt.tz_localize(None)
    return df, pd.Timestamp.now(tz="UTC")


def _chart_theme() -> alt.theme.ThemeConfig:
    axis = {
        "labelColor": INK_MUTED,
        "titleColor": INK_SECONDARY,
        "titleFontWeight": "normal",
        "gridColor": GRID,
        "domainColor": AXIS,
        "tickColor": AXIS,
        "labelFontSize": 11,
        "titleFontSize": 12,
    }
    return {
        "config": {
            "background": "transparent",
            "font": "Arial, Helvetica, sans-serif",
            "view": {"stroke": None},
            "axis": axis,
            "axisX": {"grid": False},
            "legend": {"labelColor": INK_SECONDARY, "titleColor": INK_SECONDARY, "orient": "top"},
            "header": {"labelColor": INK, "labelFontSize": 12, "labelFontWeight": 600},
            "title": {"color": INK, "anchor": "start", "fontSize": 13, "fontWeight": 600},
            "line": {"strokeWidth": 2, "color": STEAM},
            "bar": {"color": STEAM, "cornerRadiusEnd": 0},
            "point": {"color": STEAM, "filled": True, "size": 80},
            "rect": {"stroke": NAVY},
            "range": {"category": [STEAM, TWITCH]},
            "axisY": {"domain": False, "ticks": False},
        }
    }


@alt.theme.register("stream_to_steam", enable=True)
def stream_to_steam_theme() -> alt.theme.ThemeConfig:
    return _chart_theme()


def show_chart(chart: alt.TopLevelMixin) -> None:
    """Render with our chart theme instead of Streamlit's default one."""
    st.altair_chart(chart, theme=None, width="stretch")
