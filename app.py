"""CodeForge — AI-Powered Coding Challenge Factory (Streamlit entry point)."""

from __future__ import annotations

import streamlit as st

from core.config import get_config
from core.validator import is_docker_available
from database.db import DatabaseManager
from ui.benchmark_page import render_benchmark_page
from ui.challenge_page import (
    render_generate_challenges_page,
    render_reference_solutions_page,
)
from ui.dashboard import render_dashboard
from ui.history_page import render_history_page
from ui.repository_page import render_repository_page
from ui.styles import badge_html, inject_theme
from ui.validation_page import render_validation_page

PAGES = [
    "Dashboard",
    "Repository Analyzer",
    "Generate Challenges",
    "Reference Solutions",
    "Test & Validation",
    "Benchmark Results",
    "Challenge History",
]


def _init_session_state() -> None:
    defaults = {
        "workspace": None,
        "analysis": None,
        "challenges": [],
        "selected_challenge_id": None,
        "solutions": {},
        "test_suites": {},
        "validations": {},
        "quality_reports": {},
        "latest_benchmark": None,
    }
    for key, val in defaults.items():
        if key not in st.session_state:
            st.session_state[key] = val


def main() -> None:
    st.set_page_config(
        page_title="CodeForge — Coding Challenge Factory",
        page_icon="⚡",
        layout="wide",
        initial_sidebar_state="expanded",
    )
    inject_theme()
    _init_session_state()

    config = get_config()
    db = DatabaseManager(config=config)

    with st.sidebar:
        st.markdown(
            """
            <div style="padding:0.4rem 0 0.7rem 0;">
                <div style="font-size:1.35rem;font-weight:800;letter-spacing:-0.02em;color:#F8FAFC;">
                    ⚡ CodeForge
                </div>
                <div style="font-size:0.78rem;color:#94A3B8;margin-top:0.2rem;">
                    Turn Existing Codebases Into Validated Coding Challenges.
                </div>
            </div>
            """,
            unsafe_allow_html=True,
        )

        page = st.radio("Navigation", PAGES, label_visibility="collapsed")

        st.divider()
        st.markdown("**Runtime Environment**")
        api_badge = (
            badge_html("OpenAI API Ready", "blue")
            if config.has_openai_key
            else badge_html("Fallback Mode (No API Key)", "amber")
        )
        docker_badge = (
            badge_html("Docker Sandbox", "green")
            if (config.prefer_docker and is_docker_available())
            else badge_html("Local Subprocess (Non-Sandboxed)", "amber")
        )
        st.markdown(f"{api_badge}<br/>{docker_badge}", unsafe_allow_html=True)

        st.divider()
        analysis = st.session_state.get("analysis")
        if analysis is not None:
            st.markdown("**Active Repository**")
            st.caption(
                f"`{analysis.repo_name}` · {analysis.primary_language} · {analysis.total_files} files"
            )
            challenges = st.session_state.get("challenges", [])
            if challenges:
                st.caption(f"Challenges in session: {len(challenges)}")
        else:
            st.caption("No repository loaded yet.")

    if page == "Dashboard":
        render_dashboard(db, st.session_state)
    elif page == "Repository Analyzer":
        render_repository_page(config, db, st.session_state)
    elif page == "Generate Challenges":
        render_generate_challenges_page(config, db, st.session_state)
    elif page == "Reference Solutions":
        render_reference_solutions_page(config, db, st.session_state)
    elif page == "Test & Validation":
        render_validation_page(config, db, st.session_state)
    elif page == "Benchmark Results":
        render_benchmark_page(config, db, st.session_state)
    elif page == "Challenge History":
        render_history_page(db, st.session_state)


if __name__ == "__main__":
    main()
