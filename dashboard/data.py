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

# Colors from the chart palette (light mode). Text uses ink colors, never series colors.
BLUE = "#2a78d6"
ORANGE = "#eb6834"
INK = "#0b0b0b"
INK_SECONDARY = "#52514e"
INK_MUTED = "#898781"
GRID = "#e1e0d9"
AXIS = "#c3c2b7"
SEQUENTIAL_BLUE = ["#cde2fb", "#86b6ef", "#3987e5", "#1c5cab", "#0d366b"]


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
            "view": {"stroke": None},
            "axis": axis,
            "axisX": {"grid": False},
            "legend": {"labelColor": INK_SECONDARY, "titleColor": INK_SECONDARY, "orient": "top"},
            "header": {"labelColor": INK, "labelFontSize": 12, "labelFontWeight": 600},
            "title": {"color": INK, "anchor": "start", "fontSize": 13, "fontWeight": 600},
            "line": {"strokeWidth": 2, "color": BLUE},
            "bar": {"color": BLUE, "cornerRadiusEnd": 4},
            "point": {"color": BLUE, "filled": True, "size": 80},
            "range": {"category": [BLUE, ORANGE]},
        }
    }


@alt.theme.register("stream_to_steam", enable=True)
def stream_to_steam_theme() -> alt.theme.ThemeConfig:
    return _chart_theme()


def show_chart(chart: alt.TopLevelMixin) -> None:
    """Render with our chart theme instead of Streamlit's default one."""
    st.altair_chart(chart, theme=None, width="stretch")
