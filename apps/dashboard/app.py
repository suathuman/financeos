"""FinanceOS demo dashboard (ADR-0091). Run: `make demo` (= uv run streamlit run apps/dashboard/app.py).

Navigation only; the pages live in `ui.py`. `st.navigation` runs one page per script run, so switching pages
never shows leftovers of the previous page.
"""

from __future__ import annotations

import streamlit as st
import ui

PAGES = [
    st.Page(ui.overview, title="Overview", icon=":material/home:", default=True),
    st.Page(ui.data_layer, title="Data layer", icon=":material/database:", url_path="data"),
    st.Page(ui.theory, title="Theory lab", icon=":material/functions:", url_path="theory"),
    st.Page(ui.live, title="Live engine", icon=":material/play_circle:", url_path="live"),
    st.Page(ui.results, title="Results", icon=":material/insights:", url_path="results"),
    st.Page(
        ui.reproducibility, title="Reproducibility", icon=":material/verified:", url_path="reproducibility"
    ),
]

ui.setup()
page = st.navigation(PAGES)
st.sidebar.markdown(
    "<div class='fo-note'>FinanceOS (working title) · research prototype · public data · exploratory "
    "results</div>",
    unsafe_allow_html=True,
)
page.run()
