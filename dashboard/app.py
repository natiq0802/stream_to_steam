"""Entry point: `streamlit run dashboard/app.py` from the repo root."""

import streamlit as st
from ui import apply_style

st.set_page_config(
    page_title="Stream to Steam",
    page_icon=":material/sports_esports:",
    layout="wide",
    initial_sidebar_state="collapsed",
)
apply_style()

pages = st.navigation(
    [
        st.Page("views/games.py", title="Played vs watched", default=True),
        st.Page("views/health.py", title="Pipeline health"),
    ],
    position="top",
)
pages.run()
