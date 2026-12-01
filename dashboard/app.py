"""Entry point: `streamlit run dashboard/app.py` from the repo root."""

import streamlit as st

st.set_page_config(page_title="Stream to Steam", page_icon="🎮", layout="wide")

pages = st.navigation(
    [
        st.Page("views/games.py", title="Played vs watched", icon="🎮", default=True),
        st.Page("views/health.py", title="Pipeline health", icon="🩺"),
    ]
)

with st.sidebar:
    st.markdown("### Stream to Steam")
    st.caption(
        "Hourly Steam player counts and Twitch viewership for 10 games, collected by an "
        "Airflow + dbt pipeline on BigQuery. Times are US Eastern."
    )

pages.run()
