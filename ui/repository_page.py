"""Repository ingestion & AST analysis page."""

from __future__ import annotations

from pathlib import Path
from typing import Any, Dict

import pandas as pd
import streamlit as st

from core.analyzer import AnalyzerError, RepositoryAnalyzer
from core.config import Config
from core.repository_manager import RepositoryError, RepositoryManager
from database.db import DatabaseManager
from ui.styles import badge_html, render_metric_card


def _activate_repo(
    workspace,
    analysis,
    db: DatabaseManager,
    state: Dict[str, Any],
) -> None:
    db.save_repository(workspace, analysis)
    state["workspace"] = workspace
    state["analysis"] = analysis
    state["challenges"] = []
    state["selected_challenge_id"] = None
    state["solutions"] = {}
    state["test_suites"] = {}
    state["validations"] = {}
    state["quality_reports"] = {}


def render_repository_page(
    config: Config, db: DatabaseManager, state: Dict[str, Any]
) -> None:
    st.markdown("## Repository Analyzer")
    st.caption(
        "Ingest a public GitHub repository, upload a ZIP archive, or load the bundled `taskflow` sample project. "
        "Original files are never modified."
    )

    repo_mgr = RepositoryManager(config)
    analyzer = RepositoryAnalyzer(config)

    tab_zip, tab_git, tab_sample = st.tabs(
        ["Upload ZIP Archive", "Public GitHub URL", "Bundled Sample Repository"]
    )

    with tab_zip:
        uploaded = st.file_uploader(
            "Select a `.zip` repository archive (max 50 MB, secrets & build artifacts automatically excluded)",
            type=["zip"],
            key="zip_uploader",
        )
        if st.button("Extract & Analyze ZIP", type="primary", disabled=uploaded is None):
            try:
                with st.spinner("Validating archive, filtering files, and running AST analysis..."):
                    ws = repo_mgr.ingest_zip(uploaded.getvalue(), filename=uploaded.name)
                    analysis = analyzer.analyze(ws)
                    _activate_repo(ws, analysis, db, state)
                st.success(f"Analyzed `{ws.name}` ({analysis.total_files} files, {analysis.total_lines} lines).")
            except (RepositoryError, AnalyzerError) as exc:
                st.error(f"Repository Error: {exc}")

    with tab_git:
        gh_url = st.text_input(
            "Public GitHub Repository HTTPS URL",
            placeholder="https://github.com/psf/requests",
            key="gh_url_input",
        )
        if st.button("Clone & Analyze Repository", type="primary"):
            try:
                with st.spinner("Cloning public repository (shallow depth=1) and analyzing AST..."):
                    ws = repo_mgr.ingest_github(gh_url)
                    analysis = analyzer.analyze(ws)
                    _activate_repo(ws, analysis, db, state)
                st.success(f"Cloned and analyzed `{ws.name}` ({analysis.total_files} files).")
            except (RepositoryError, AnalyzerError) as exc:
                st.error(f"GitHub Ingestion Error: {exc}")

    with tab_sample:
        sample_path = config.sample_repo_dir
        st.markdown(
            f"Load the bundled **`taskflow`** Python project (`{sample_path.name}/`) containing "
            "task scheduling, invoice calculation, repository storage, and existing Pytest tests."
        )
        if st.button("Load & Analyze Sample Repository", type="primary"):
            try:
                with st.spinner("Copying sample repository to isolated snapshot & analyzing..."):
                    ws = repo_mgr.ingest_local_directory(
                        sample_path, name="taskflow-sample", source_type="sample"
                    )
                    analysis = analyzer.analyze(ws)
                    _activate_repo(ws, analysis, db, state)
                st.success(f"Loaded and analyzed `{ws.name}` ({analysis.total_files} files).")
            except (RepositoryError, AnalyzerError) as exc:
                st.error(f"Sample Load Error: {exc}")

    analysis = state.get("analysis")
    workspace = state.get("workspace")
    if analysis is None:
        st.info("Select an input source above to inspect a codebase.")
        return

    st.divider()
    st.markdown(f"### Analysis Report: `{analysis.repo_name}`")

    for warn in analysis.warnings:
        st.warning(warn)

    if workspace and workspace.secret_files_excluded:
        st.info(
            f"Security scrub: excluded {len(workspace.secret_files_excluded)} secret/env file(s) from snapshot & AI context."
        )

    m1, m2, m3, m4 = st.columns(4)
    with m1:
        render_metric_card("Primary Language", analysis.primary_language, "Detected from source files")
    with m2:
        render_metric_card("Source Files", str(analysis.total_files), f"{analysis.total_lines} total lines")
    with m3:
        render_metric_card("Python Modules", str(len(analysis.modules)), f"{len(analysis.test_files)} test file(s)")
    with m4:
        render_metric_card(
            "Frameworks",
            str(len(analysis.frameworks)),
            ", ".join(analysis.frameworks[:3]) or "Standard Library",
        )

    col_a, col_b = st.columns([1.0, 1.2])
    with col_a:
        st.markdown("#### Directory Structure")
        st.code(analysis.directory_tree, language="text")

        st.markdown("#### Languages & Dependencies")
        if analysis.languages:
            lang_df = pd.DataFrame(
                [{"Language": k, "Files": v} for k, v in analysis.languages.items()]
            )
            st.dataframe(lang_df, width="stretch", hide_index=True)

        deps_str = ", ".join(analysis.dependencies) if analysis.dependencies else "None declared"
        st.markdown(f"**Detected Dependencies:** `{deps_str}`")
        fw_badges = " ".join(badge_html(fw, "indigo") for fw in analysis.frameworks) or badge_html("Stdlib", "blue")
        st.markdown(f"**Frameworks / Tooling:** {fw_badges}", unsafe_allow_html=True)

    with col_b:
        st.markdown("#### Existing Features & Functionality")
        if analysis.existing_features:
            for feat in analysis.existing_features:
                st.markdown(f"- {feat}")
        else:
            st.caption("No docstrings or public symbols extracted.")

        st.markdown("#### Detected New Feature Opportunities")
        if analysis.feature_opportunities:
            for opp in analysis.feature_opportunities:
                st.markdown(
                    f"- **{opp['area']}** (`{opp['target']}`): {opp['description']}"
                )

    st.markdown("#### AST Symbol Inventory")
    rows = []
    for mod in analysis.modules:
        cls_names = ", ".join(c.name for c in mod.classes) or "-"
        fn_names = ", ".join(f.name for f in mod.functions) or "-"
        rows.append(
            {
                "Module": mod.path,
                "Type": "Test" if mod.is_test else "Source",
                "Lines": mod.lines,
                "Classes": cls_names,
                "Top Functions": fn_names,
                "Imports": ", ".join(mod.imports[:6]) or "-",
            }
        )
    if rows:
        st.dataframe(pd.DataFrame(rows), width="stretch", hide_index=True)
