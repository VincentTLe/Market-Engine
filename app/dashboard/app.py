from __future__ import annotations

from pathlib import Path

import streamlit as st

from app.core.config import get_settings

settings = get_settings()
db_path = settings.database_url.removeprefix("sqlite+aiosqlite:///")

st.set_page_config(page_title="Market Scenario Engine", layout="wide")
st.title("Market Scenario Engine")
st.caption("Reverse-engineering prediction markets into evidence, flow, and scenarios.")

left, right = st.columns(2)
left.metric("Tracked families", len(settings.family_config))
right.metric("Fetch interval (minutes)", settings.fetch_interval_minutes)

st.subheader("Current Status")
st.write(
    "This scaffold includes typed models, flow analysis, scenario synthesis helpers, "
    "database initialization, and evaluation utilities."
)

st.subheader("Configured Families")
for family_name, family_config in settings.family_config.items():
    st.write(
        f"- `{family_name}`: sources={family_config.sources}, "
        f"decay={family_config.evidence_decay_hours}h, "
        f"large-trade-threshold=${family_config.flow_large_trade_threshold_usd:.0f}"
    )

st.subheader("Local Storage")
st.write(f"Database: `{db_path}`")
st.write(f"Database file exists: `{Path(db_path).exists()}`")
st.write(f"Chroma directory: `{settings.chroma_persist_directory}`")
