"""Challenge generation and reference solution UI pages."""

from __future__ import annotations

import html
from typing import Any, Dict

import streamlit as st

from core.challenge_generator import ChallengeGenerator, GenerationError
from core.config import Config
from core.quality_evaluator import QualityEvaluator
from core.solution_generator import SolutionGenerator
from database.db import DatabaseManager
from ui.styles import badge_html


def render_generate_challenges_page(
    config: Config, db: DatabaseManager, state: Dict[str, Any]
) -> None:
    st.markdown("## Generate Coding Challenges")
    analysis = state.get("analysis")
    if analysis is None:
        st.warning("Analyze a repository first on the **Repository Analyzer** page.")
        return

    st.caption(
        f"Active repository: **`{analysis.repo_name}`** ({analysis.primary_language}, {len(analysis.non_test_modules())} non-test modules)"
    )

    c1, c2, c3 = st.columns([1, 1, 1.2])
    with c1:
        count = st.number_input("Number of Challenges", min_value=1, max_value=6, value=3, step=1)
    with c2:
        seed = st.number_input("Generation Seed", min_value=0, max_value=999999, value=42, step=1)
    with c3:
        mode_options = ["auto", "fallback", "llm"]
        default_label = "OpenAI API Available" if config.has_openai_key else "No OpenAI Key (Fallback Active)"
        mode = st.selectbox(
            f"Generation Mode ({default_label})",
            options=mode_options,
            index=0,
            help="auto uses OpenAI if OPENAI_API_KEY is set, otherwise runs the deterministic AST fallback generator.",
        )

    if st.button("Generate Challenges", type="primary"):
        generator = ChallengeGenerator(config)
        evaluator = QualityEvaluator()
        try:
            with st.spinner("Synthesizing repository-grounded coding challenges..."):
                challenges = generator.generate(
                    analysis=analysis,
                    count=int(count),
                    seed=int(seed),
                    mode=mode,
                )
            state["challenges"] = challenges
            if challenges:
                state["selected_challenge_id"] = challenges[0].id
            for ch in challenges:
                q_rep = evaluator.evaluate(ch, analysis)
                state["quality_reports"][ch.id] = q_rep
                db.save_challenge(ch, quality=q_rep)
            gen_label = "OpenAI LLM" if challenges and challenges[0].generation_mode == "llm" else "Deterministic Fallback"
            st.success(f"Generated {len(challenges)} distinct challenges ({gen_label}).")
        except GenerationError as exc:
            st.error(f"Challenge Generation Error: {exc}")

    challenges = state.get("challenges", [])
    if not challenges:
        st.info("Click **Generate Challenges** to create 3 distinct tasks tailored to this repository.")
        return

    st.divider()
    titles = {c.id: f"{idx + 1}. [{c.difficulty_level}] {c.title}" for idx, c in enumerate(challenges)}
    current_id = state.get("selected_challenge_id")
    ids = [c.id for c in challenges]
    default_idx = ids.index(current_id) if current_id in ids else 0
    chosen_id = st.selectbox(
        "Select Active Challenge for Solution & Validation",
        options=ids,
        index=default_idx,
        format_func=lambda cid: titles[cid],
    )
    state["selected_challenge_id"] = chosen_id

    for ch in challenges:
        is_selected = ch.id == chosen_id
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
        sel_badge = badge_html("ACTIVE CHALLENGE", "green") if is_selected else ""

        with st.expander(
            f"{'★ ' if is_selected else ''}{ch.title} ({ch.difficulty_level} · {ch.estimated_completion_time})",
            expanded=is_selected,
        ):
            st.markdown(
                f"{badge_html(ch.difficulty_level, diff_tone)} {mode_badge} {sel_badge}",
                unsafe_allow_html=True,
            )
            st.markdown(f"**Problem Description**\n\n{ch.problem_description}")
            st.markdown(f"**Business Context**\n\n{ch.business_context}")
            st.markdown(f"**Expected Behavior**\n\n{ch.expected_behavior}")

            col_l, col_r = st.columns(2)
            with col_l:
                st.markdown("**Technical Requirements**")
                for req in ch.technical_requirements:
                    st.markdown(f"- {req}")
                st.markdown("**Relevant Repository Files**")
                for rf in ch.relevant_files:
                    st.markdown(f"- `{rf}`")
            with col_r:
                st.markdown("**Acceptance Criteria**")
                for ac in ch.acceptance_criteria:
                    st.markdown(f"- {ac}")
                st.markdown("**Edge Cases**")
                for ec in ch.edge_cases:
                    st.markdown(f"- {ec}")


def render_reference_solutions_page(
    config: Config, db: DatabaseManager, state: Dict[str, Any]
) -> None:
    st.markdown("## Reference Solutions")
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
        "Target Challenge",
        options=ids,
        index=default_idx,
        format_func=lambda cid: titles[cid],
        key="sol_challenge_select",
    )
    state["selected_challenge_id"] = selected_id
    challenge = next(c for c in challenges if c.id == selected_id)

    c1, c2 = st.columns([1, 2])
    with c1:
        sol_mode = st.selectbox(
            "Implementation Mode",
            options=["auto", "fallback", "llm"],
            index=0,
            key="sol_mode_select",
        )
    with c2:
        st.markdown(
            f"<div style='padding-top:1.75rem;color:#94A3B8;font-size:0.86rem;'>"
            f"Target module: <code>{html.escape(challenge.target_module)}</code> · Original repository snapshot remains untouched.</div>",
            unsafe_allow_html=True,
        )

    if st.button("Generate Reference Implementation", type="primary"):
        sol_gen = SolutionGenerator(config)
        evaluator = QualityEvaluator()
        try:
            with st.spinner("Generating reference implementation without modifying source snapshot..."):
                solution = sol_gen.generate(challenge, analysis, mode=sol_mode)
            state["solutions"][challenge.id] = solution
            db.save_solution(solution)
            q_rep = evaluator.evaluate(
                challenge,
                analysis,
                solution=solution,
                test_suite=state["test_suites"].get(challenge.id),
                validation=state["validations"].get(challenge.id),
            )
            state["quality_reports"][challenge.id] = q_rep
            db.update_challenge_quality(challenge.id, q_rep)
            st.success(
                f"Generated reference solution ({len(solution.file_changes)} file change(s), mode={solution.generation_mode})."
            )
        except GenerationError as exc:
            st.error(f"Solution Generation Error: {exc}")

    solution = state["solutions"].get(challenge.id)
    if solution is None:
        st.info("Click **Generate Reference Implementation** to create the solution for this challenge.")
        return

    st.divider()
    mode_badge = (
        badge_html("OpenAI LLM Solution", "blue")
        if solution.generation_mode == "llm"
        else badge_html("Deterministic Fallback Solution", "amber")
    )
    st.markdown(mode_badge, unsafe_allow_html=True)
    st.markdown("### Implementation Explanation")
    st.markdown(solution.explanation)

    st.markdown("### Generated File Changes")
    for fc in solution.file_changes:
        action_tone = "green" if fc.action == "create" else "indigo"
        st.markdown(
            f"{badge_html(fc.action.upper(), action_tone)} <code>{html.escape(fc.path)}</code>",
            unsafe_allow_html=True,
        )
        tab_code, tab_diff = st.tabs(["Full Generated Code", "Unified Diff"])
        with tab_code:
            lang = "python" if fc.path.endswith(".py") else "text"
            st.code(fc.content, language=lang)
        with tab_diff:
            st.code(fc.diff or "(new file)", language="diff")
