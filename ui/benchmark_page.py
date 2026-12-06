"""Diversity, repeatability, and validation benchmark dashboard page."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

from core.benchmark import BenchmarkRunner
from core.challenge_generator import GenerationError
from core.config import Config
from database.db import DatabaseManager
from ui.styles import render_metric_card


def render_benchmark_page(
    config: Config, db: DatabaseManager, state: Dict[str, Any]
) -> None:
    st.markdown("## Diversity & Repeatability Benchmarks")
    st.caption(
        "Measure challenge diversity, pairwise similarity / duplicate detection, deterministic seed "
        "repeatability, solution validity, and test execution rates across multiple challenges."
    )

    analysis = state.get("analysis")
    if analysis is not None:
        st.markdown(f"**Active Repository:** `{analysis.repo_name}`")
        c1, c2, c3, c4 = st.columns(4)
        with c1:
            num_challenges = st.number_input("Challenges to Generate", min_value=2, max_value=8, value=5, step=1)
        with c2:
            seed = st.number_input("Fixed Seed", min_value=0, max_value=999999, value=42, step=1)
        with c3:
            sim_threshold = st.slider("Duplicate Similarity Threshold", min_value=0.35, max_value=0.95, value=0.65, step=0.05)
        with c4:
            mode = st.selectbox("Generator Mode", options=["auto", "fallback", "llm"], index=0)

        col_opt1, col_opt2, col_opt3 = st.columns([1, 1, 1.5])
        with col_opt1:
            execute_val = st.checkbox("Run full solution + Pytest validation", value=True)
        with col_opt2:
            check_repeat = st.checkbox("Verify fixed-seed repeatability", value=True)
        with col_opt3:
            run_clicked = st.button("Run Benchmark Experiment", type="primary", width="stretch")

        if run_clicked:
            runner = BenchmarkRunner(config)
            try:
                with st.spinner("Running benchmark experiment (generating, comparing, validating, exporting)..."):
                    report = runner.run(
                        analysis=analysis,
                        count=int(num_challenges),
                        seed=int(seed),
                        mode=mode,
                        similarity_threshold=float(sim_threshold),
                        execute_validation=execute_val,
                        check_repeatability=check_repeat,
                    )
                db.save_benchmark(report)
                state["latest_benchmark"] = report.to_dict()
                st.success(
                    f"Benchmark `{report.benchmark_id}` completed in {report.total_duration_seconds:.2f}s "
                    f"(saved JSON & CSV to `generated/reports/`)."
                )
            except GenerationError as exc:
                st.error(f"Benchmark Error: {exc}")
    else:
        st.info("Analyze a repository on **Repository Analyzer** to launch a new benchmark, or inspect saved benchmark reports below.")

    # Load latest or historical benchmark
    saved_benchmarks = db.list_benchmarks(limit=20)
    bench_data = state.get("latest_benchmark")
    if not bench_data and saved_benchmarks:
        bench_data = saved_benchmarks[0]["data"]

    if saved_benchmarks:
        st.divider()
        options = {b["benchmark_id"]: f"{b['benchmark_id']} — {b['repo_name']} (seed={b['seed']}, {b['mode']})" for b in saved_benchmarks}
        current_bid = bench_data["benchmark_id"] if bench_data else saved_benchmarks[0]["benchmark_id"]
        ids = list(options.keys())
        idx = ids.index(current_bid) if current_bid in ids else 0
        chosen_bid = st.selectbox("Select Benchmark Report", options=ids, index=idx, format_func=lambda k: options[k])
        bench_data = next(b["data"] for b in saved_benchmarks if b["benchmark_id"] == chosen_bid)

    if not bench_data:
        return

    st.markdown(f"### Experiment Summary: `{bench_data['benchmark_id']}`")
    m1, m2, m3, m4, m5 = st.columns(5)
    with m1:
        render_metric_card(
            "Diversity Score",
            f"{bench_data['diversity_score'] * 100:.1f}%",
            f"Avg similarity: {bench_data['avg_pairwise_similarity']:.3f}",
        )
    with m2:
        render_metric_card(
            "Unique Challenges",
            f"{bench_data['unique_count']} / {bench_data['generated_count']}",
            f"{len(bench_data['duplicate_pairs'])} duplicate pair(s)",
        )
    with m3:
        rep_val = f"{bench_data['repeatability_match_rate'] * 100:.0f}%" if bench_data.get("repeatability_match_rate") is not None else "N/A"
        render_metric_card(
            "Repeatability",
            rep_val,
            f"Seed={bench_data['seed']} ({'Verified' if bench_data['repeatability_verified'] else 'Variance'})",
        )
    with m4:
        render_metric_card(
            "Validation Pass",
            f"{bench_data['validation_pass_rate'] * 100:.1f}%",
            f"Test pass rate: {bench_data['test_pass_rate'] * 100:.1f}%",
        )
    with m5:
        render_metric_card(
            "Avg Quality",
            f"{bench_data['avg_quality_score']:.1f} / 100",
            f"File cov: {bench_data['file_coverage_ratio'] * 100:.0f}%",
        )

    items = bench_data.get("items", [])
    if items:
        st.markdown("#### Per-Challenge Execution & Quality Matrix")
        df = pd.DataFrame(items)
        st.dataframe(df, width="stretch", hide_index=True)

        ch_left, ch_right = st.columns(2)
        with ch_left:
            fig_q = px.bar(
                df,
                x="archetype",
                y="quality_score",
                color="difficulty",
                title="Quality Score by Challenge Archetype & Difficulty",
                template="plotly_dark",
            )
            fig_q.update_layout(
                paper_bgcolor="rgba(0,0,0,0)",
                plot_bgcolor="rgba(14,21,37,0.7)",
                height=320,
            )
            st.plotly_chart(fig_q, width="stretch")

        with ch_right:
            matrix = bench_data.get("pairwise_matrix", [])
            if matrix:
                labels = [f"C{i+1}" for i in range(len(matrix))]
                fig_heat = go.Figure(
                    data=go.Heatmap(
                        z=matrix,
                        x=labels,
                        y=labels,
                        colorscale="Blues",
                        zmin=0,
                        zmax=1,
                    )
                )
                fig_heat.update_layout(
                    title="Pairwise Challenge Similarity Matrix",
                    template="plotly_dark",
                    paper_bgcolor="rgba(0,0,0,0)",
                    plot_bgcolor="rgba(14,21,37,0.7)",
                    height=320,
                )
                st.plotly_chart(fig_heat, width="stretch")

    dups = bench_data.get("duplicate_pairs", [])
    if dups:
        st.warning(f"Detected {len(dups)} high-similarity pair(s) above threshold {bench_data['similarity_threshold']}:")
        st.dataframe(pd.DataFrame(dups), width="stretch", hide_index=True)
    else:
        st.success("No duplicate or near-duplicate challenges detected above threshold.")

    dl1, dl2 = st.columns(2)
    with dl1:
        st.download_button(
            "Download Benchmark JSON",
            data=json.dumps(bench_data, indent=2),
            file_name=f"{bench_data['benchmark_id']}.json",
            mime="application/json",
            width="stretch",
        )
    with dl2:
        csv_text = ""
        csv_path = bench_data.get("csv_path")
        if csv_path and Path(csv_path).is_file():
            csv_text = Path(csv_path).read_text(encoding="utf-8")
        elif items:
            csv_text = pd.DataFrame(items).to_csv(index=False)
        st.download_button(
            "Download Benchmark CSV",
            data=csv_text,
            file_name=f"{bench_data['benchmark_id']}.csv",
            mime="text/csv",
            width="stretch",
        )
