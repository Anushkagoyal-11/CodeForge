"""Challenge history browser & artifact inspection page."""

from __future__ import annotations

import json
from typing import Any, Dict

import pandas as pd
import streamlit as st

from database.db import DatabaseManager
from ui.styles import badge_html


def render_history_page(db: DatabaseManager, state: Dict[str, Any]) -> None:
    st.markdown("## Challenge History")
    st.caption("Browse previously analyzed repositories, persisted challenges, solutions, tests, and validation logs.")

    repos = db.list_repositories(limit=30)
    challenges = db.list_challenges(limit=100)

    if not challenges:
        st.info("No saved challenges in SQLite history yet.")
        return

    repo_names = {r["repo_id"]: r["name"] for r in repos}
    table_rows = []
    for row in challenges:
        ch = row["challenge"]
        qual = row["quality"]
        val = db.get_latest_validation(ch.id)
        table_rows.append(
            {
                "ID": ch.id,
                "Repository": repo_names.get(ch.repo_id, ch.repo_id),
                "Title": ch.title,
                "Difficulty": ch.difficulty_level,
                "Mode": ch.generation_mode,
                "Quality": f"{qual.total_score}/100 ({qual.grade})" if qual else "-",
                "Validation": val.overall_status if val else "Not Run",
                "Tests": f"{val.passed_tests}/{val.total_tests}" if val else "-",
                "Created": ch.created_at[:19].replace("T", " "),
            }
        )

    st.dataframe(pd.DataFrame(table_rows), width="stretch", hide_index=True)

    st.divider()
    options = {row["challenge"].id: f"{row['challenge'].id} — {row['challenge'].title}" for row in challenges}
    selected_id = st.selectbox("Inspect Saved Challenge Bundle", options=list(options.keys()), format_func=lambda k: options[k])

    ch = db.get_challenge(selected_id)
    sol = db.get_solution(selected_id)
    suite = db.get_test_suite(selected_id)
    val = db.get_latest_validation(selected_id)
    analysis = db.get_analysis(ch.repo_id) if ch else None

    if ch:
        if st.button("Load Challenge & Repository Into Active Session"):
            if analysis:
                state["analysis"] = analysis
            state["challenges"] = [row["challenge"] for row in challenges if row["challenge"].repo_id == ch.repo_id]
            state["selected_challenge_id"] = ch.id
            if sol:
                state["solutions"][ch.id] = sol
            if suite:
                state["test_suites"][ch.id] = suite
            if val:
                state["validations"][ch.id] = val
            st.success("Loaded challenge bundle into active session. Navigate to Reference Solutions or Test & Validation.")

        t1, t2, t3, t4 = st.tabs(["Specification", "Reference Solution", "Generated Tests", "Validation Report"])
        with t1:
            st.json(ch.to_dict())
        with t2:
            if sol:
                st.markdown(sol.explanation)
                for fc in sol.file_changes:
                    st.markdown(f"**{fc.action.upper()}** `{fc.path}`")
                    st.code(fc.content, language="python" if fc.path.endswith(".py") else "text")
            else:
                st.info("No reference solution saved for this challenge.")
        with t3:
            if suite:
                st.code(suite.test_code, language="python")
            else:
                st.info("No test suite saved for this challenge.")
        with t4:
            if val:
                st.markdown(
                    badge_html(val.overall_status, "green" if val.overall_status == "VALIDATED" else "rose")
                    + badge_html(val.sandbox_label, "blue" if val.execution_mode == "docker_sandbox" else "amber"),
                    unsafe_allow_html=True,
                )
                st.code(val.raw_output or "(no output)", language="text")
            else:
                st.info("No validation report recorded yet.")

        bundle = {
            "challenge": ch.to_dict(),
            "solution": sol.to_dict() if sol else None,
            "test_suite": suite.to_dict() if suite else None,
            "validation": val.to_dict() if val else None,
        }
        st.download_button(
            "Export Full Challenge Bundle (JSON)",
            data=json.dumps(bundle, indent=2),
            file_name=f"{ch.id}_bundle.json",
            mime="application/json",
        )
