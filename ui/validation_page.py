"""Automated test generation, isolated validation, and challenge quality scoring page."""

from __future__ import annotations

import html
from typing import Any, Dict

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from core.challenge_generator import GenerationError
from core.config import Config
from core.quality_evaluator import QualityEvaluator
from core.test_generator import TestGenerator
from core.validator import ValidationEngine, is_docker_available
from database.db import DatabaseManager
from ui.motion_components import render_motion_quality_panel
from ui.styles import badge_html, render_metric_card


def render_validation_page(
    config: Config, db: DatabaseManager, state: Dict[str, Any]
) -> None:
    st.markdown("## Test & Validation Engine")
    analysis = state.get("analysis")
    challenges = state.get("challenges", [])
    if analysis is None or not challenges:
        st.warning("Analyze a repository and generate challenges first.")
        return

    titles = {c.id: f"[{c.difficulty_level}] {c.title}" for c in challenges}
    ids = [c.id for c in challenges]
    current_id = state.get("selected_challenge_id")
    default_idx = ids.index(current_id) if current_id in ids else 0

    selected_id = st.selectbox(
        "Challenge to Test & Validate",
        options=ids,
        index=default_idx,
        format_func=lambda cid: titles[cid],
        key="val_challenge_select",
    )
    state["selected_challenge_id"] = selected_id
    challenge = next(c for c in challenges if c.id == selected_id)
    solution = state["solutions"].get(challenge.id)

    docker_ready = config.prefer_docker and is_docker_available()
    env_badge = (
        badge_html("Docker Sandbox Available", "green")
        if docker_ready
        else badge_html("Non-Sandboxed Local Subprocess (Docker unavailable)", "amber")
    )
    st.markdown(f"**Execution Environment:** {env_badge}", unsafe_allow_html=True)

    col_btn1, col_btn2, col_btn3 = st.columns(3)
    with col_btn1:
        test_mode = st.selectbox("Test Gen Mode", options=["auto", "fallback", "llm"], index=0)
    with col_btn2:
        gen_tests_clicked = st.button("1. Generate Pytest Suite", width="stretch")
    with col_btn3:
        run_val_clicked = st.button(
            "2. Run Isolated Validation",
            type="primary",
            width="stretch",
            disabled=solution is None,
        )

    if solution is None:
        st.info("Generate a reference implementation on **Reference Solutions** before running validation.")

    evaluator = QualityEvaluator()

    if gen_tests_clicked:
        tgen = TestGenerator(config)
        try:
            with st.spinner("Generating independent Pytest suite (normal, edge, invalid, error, regression)..."):
                target_files = [fc.path for fc in solution.file_changes] if solution else challenge.relevant_files
                suite = tgen.generate(challenge, analysis, target_files=target_files, mode=test_mode)
            state["test_suites"][challenge.id] = suite
            db.save_test_suite(suite)
            q_rep = evaluator.evaluate(
                challenge,
                analysis,
                solution=solution,
                test_suite=suite,
                validation=state["validations"].get(challenge.id),
            )
            state["quality_reports"][challenge.id] = q_rep
            db.update_challenge_quality(challenge.id, q_rep)
            st.success(f"Generated `{suite.test_file_path}` ({suite.test_count} test function(s)).")
        except GenerationError as exc:
            st.error(f"Test Generation Error: {exc}")

    if run_val_clicked:
        suite = state["test_suites"].get(challenge.id)
        if suite is None:
            st.error("Generate the Pytest suite first before running validation.")
        else:
            engine = ValidationEngine(config)
            with st.spinner("Creating isolated working copy, applying solution, and executing Pytest..."):
                report = engine.validate(analysis, solution, suite)
            state["validations"][challenge.id] = report
            db.save_validation(report)
            q_rep = evaluator.evaluate(
                challenge,
                analysis,
                solution=solution,
                test_suite=suite,
                validation=report,
            )
            state["quality_reports"][challenge.id] = q_rep
            db.update_challenge_quality(challenge.id, q_rep)
            if report.overall_status == "VALIDATED":
                st.success(f"Validation passed: {report.passed_tests}/{report.total_tests} generated tests passed.")
            else:
                st.warning(f"Validation finished with status: {report.overall_status}")

    suite = state["test_suites"].get(challenge.id)
    report = state["validations"].get(challenge.id)
    quality = state["quality_reports"].get(challenge.id) or evaluator.evaluate(
        challenge, analysis, solution=solution, test_suite=suite, validation=report
    )

    if suite is not None:
        st.divider()
        st.markdown("### Generated Pytest Suite")
        cats = " ".join(badge_html(cat, "indigo") for cat in suite.categories_covered)
        st.markdown(
            f"`{suite.test_file_path}` · **{suite.test_count}** tests · {cats}",
            unsafe_allow_html=True,
        )
        with st.expander("View Generated Pytest Code", expanded=(report is None)):
            st.code(suite.test_code, language="python")

    if report is not None:
        st.divider()
        st.markdown("### Validation Execution Report")
        if report.execution_mode != "docker_sandbox":
            st.warning(
                f"Execution Environment Notice: **{report.sandbox_label}**. "
                "Docker was not available, so Pytest ran in an isolated temporary directory with secret-stripped environment variables."
            )

        r1, r2, r3, r4 = st.columns(4)
        with r1:
            render_metric_card("Overall Status", report.overall_status, f"Execution: {report.execution_status}")
        with r2:
            render_metric_card("Total Tests", str(report.total_tests), f"Duration: {report.duration_seconds:.2f}s")
        with r3:
            render_metric_card("Passed Tests", str(report.passed_tests), f"Pass rate: {report.pass_rate}%")
        with r4:
            render_metric_card(
                "Failed / Errors",
                str(report.failed_tests),
                f"Existing repo tests: {report.existing_tests_passed}/{report.existing_tests_total} ({report.existing_tests_status})",
            )

        if report.test_cases:
            tc_df = pd.DataFrame([tc.to_dict() for tc in report.test_cases])
            st.dataframe(tc_df, width="stretch", hide_index=True)

        if report.error_messages:
            st.markdown("**Error Messages**")
            for err in report.error_messages:
                st.error(err)

        with st.expander("Raw Pytest Output", expanded=(report.overall_status != "VALIDATED")):
            st.code(report.raw_output or "(no output)", language="text")
            if report.existing_tests_output:
                st.markdown("**Existing Repository Test Output**")
                st.code(report.existing_tests_output, language="text")

    st.divider()
    st.markdown("### Challenge Quality Evaluation (0–100)")
    st.caption(quality.evaluation_principle)

    render_motion_quality_panel(quality.to_dict())

    if quality.notes:
        st.markdown("**Reviewer Notes**")
        for note in quality.notes:
            st.markdown(f"- {note}")

    dims = list(quality.breakdown.keys())
    labels = [d.replace("_", " ").title() for d in dims]
    scores = [quality.breakdown[d]["score"] for d in dims]
    maxes = [quality.breakdown[d]["max"] for d in dims]
    pcts = [round((s / m) * 100.0, 1) if m else 0.0 for s, m in zip(scores, maxes)]

    with st.expander("Interactive Quality Breakdown Chart", expanded=False):
        fig = go.Figure(
            go.Bar(
                x=pcts,
                y=labels,
                orientation="h",
                text=[f"{s}/{m} ({p}%)" for s, m, p in zip(scores, maxes, pcts)],
                textposition="auto",
                marker=dict(color="#38BDF8"),
            )
        )
        fig.update_layout(
            template="plotly_dark",
            paper_bgcolor="rgba(0,0,0,0)",
            plot_bgcolor="rgba(14,21,37,0.7)",
            xaxis=dict(range=[0, 105], title="Dimension Attainment (%)"),
            yaxis=dict(autorange="reversed"),
            height=260,
            margin=dict(l=10, r=10, t=10, b=30),
        )
        st.plotly_chart(fig, width="stretch")
