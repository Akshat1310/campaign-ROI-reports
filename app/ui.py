"""Shared page furniture: colours (the Power BI report theme) and the footer."""

from __future__ import annotations

import altair as alt
import streamlit as st

BLUE = "#257DE0"  # SMS / the selected ranking
ORANGE = "#F47230"  # comparison line
GREY = "#5B6770"  # control / reference
LIGHT_BLUE = "#8FB8EB"  # interval band
PASS_BG = "#D8F0E0"
FAIL_BG = "#F8DCDC"
AXIS = {"labelColor": "#666666", "titleColor": "#191919", "gridColor": "#EEF0F2"}


def chart(c: alt.Chart, height: int = 320) -> None:
    c = c.properties(height=height).configure_axis(**AXIS).configure_view(stroke=None)
    st.altair_chart(c, use_container_width=True)


def footer() -> None:
    st.divider()
    st.caption(
        "Data: X5 Retail Group (RetailHero hackathon, 2019), used for non-commercial "
        "educational purposes, and Kevin Hillstrom's MineThatData e-mail experiment. "
        "The data is a frozen experiment, so this app is interactive but not refreshed. "
        "Every figure comes from the project's published result tables and matches the "
        "Excel model and the Power BI report. "
        "Code and method: [GitHub](https://github.com/Akshat1310/campaign-ROI-reports)."
    )
