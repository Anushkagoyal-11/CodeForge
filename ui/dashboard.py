"""Main CodeForge overview dashboard."""

from __future__ import annotations

import html
from typing import Any, Dict

import streamlit as st

from database.db import DatabaseManager
from ui.motion_components import render_motion_hero_and_kpis, render_motion_pipeline
from ui.styles import badge_html


def render_dashboard(db: DatabaseManager, state: Dict[str, Any]) -> None:
    stats = db.get_dashboard_stats()
    render_motion_hero_and_kpis(stats)

    st.markdown("### Challenge Factory Pipeline")
    selected_id = state.get("selected_challenge_id")
    solutions = state.get("solutions", {})
    test_suites = state.get("test_suites", {})
    validations = state.get("validations", {})

    render_motion_pipeline(
        has_repo=state.get("workspace") is not None,
        has_analysis=state.get("analysis") is not None,
        has_challenges=bool(state.get("challenges")),
        has_solution=bool(selected_id and selected_id in solutions),
        has_tests=bool(selected_id and selected_id in test_suites),
        has_validation=bool(selected_id and selected_id in validations),
    )

    left, right = st.columns([1.25, 1.0])
    with left:
        st.markdown("### Recent Challenges")
        recent_challenges = db.list_challenges(limit=6)
        if not recent_challenges:
            st.info(
                "No challenges generated yet. Go to **Repository Analyzer** to ingest a ZIP, GitHub URL, or the bundled sample repository."
            )
        else:
            for row in recent_challenges:
                ch = row["challenge"]
                qual = row["quality"]
                mode_badge = (
                    badge_html("OpenAI LLM", "blue")
                    if ch.generation_mode == "llm"
                    else badge_html("Deterministic Fallback", "amber")
                )
                diff_tone = (
                    "green"
                    if ch.difficulty_level == "Beginner"
                    else ("indigo" if ch.difficulty_level == "Intermediate" else "rose")
                )
                diff_badge = badge_html(ch.difficulty_level, diff_tone)
                qual_badge = (
                    badge_html(f"Quality {qual.total_score}/100 ({qual.grade})", "green")
                    if qual
                    else ""
                )
                st.markdown(
                    f"""
                    <div class="cf-card">
                        <div style="font-weight:700;font-size:0.98rem;color:#F8FAFC;">{html.escape(ch.title)}</div>
                        <div style="margin-top:0.35rem;">{diff_badge}{mode_badge}{qual_badge}</div>
                        <div style="color:#94A3B8;font-size:0.83rem;margin-top:0.45rem;">
                            Target: <code>{html.escape(ch.target_module or 'N/A')}</code> · Est. {html.escape(ch.estimated_completion_time)}
                        </div>
                    </div>
                    """,
                    unsafe_allow_html=True,
                )

    with right:
        st.markdown("### Latest Validation Activity")
        validations_list = db.list_validations(limit=6)
        if not validations_list:
            st.info("No validations executed yet. Generate a solution & tests, then run the Validation Engine.")
        else:
            for item in validations_list:
                rep = item["report"]
                title = item.get("challenge_title") or rep.challenge_id
                tone = "green" if rep.overall_status == "VALIDATED" else ("amber" if rep.overall_status == "PARTIAL" else "rose")
                sandbox_tone = "green" if rep.execution_mode == "docker_sandbox" else "amber"
                sandbox_short = "Docker Sandbox" if rep.execution_mode == "docker_sandbox" else "Non-Sandboxed Subprocess"
                st.markdown(
                    f"""
                    <div class="cf-card">
                        <div style="display:flex;justify-content:space-between;align-items:center;">
                            <span style="font-weight:700;font-size:0.92rem;">{html.escape(str(title)[:56])}</span>
                            {badge_html(rep.overall_status, tone)}
                        </div>
                        <div style="color:#94A3B8;font-size:0.82rem;margin-top:0.35rem;">
                            Tests: <b>{rep.passed_tests}/{rep.total_tests}</b> passed ({rep.pass_rate}%) · {rep.duration_seconds:.2f}s
                        </div>
                        <div style="margin-top:0.35rem;">{badge_html(sandbox_short, sandbox_tone)}</div>
                    </div>
                    """,
                    unsafe_allow_html=True,
                )
