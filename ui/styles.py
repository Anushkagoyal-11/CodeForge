"""Shared dark developer SaaS theme, badges, cards, and pipeline visualization."""

from __future__ import annotations

import html
from typing import Dict, List, Optional

import streamlit as st


CUSTOM_CSS = """
<style>
@import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700;800&family=JetBrains+Mono:wght@400;500;600&display=swap');

:root {
    --cf-bg: #070B14;
    --cf-surface: #0E1525;
    --cf-surface-2: #141E33;
    --cf-border: rgba(148, 163, 184, 0.16);
    --cf-text: #F1F5F9;
    --cf-muted: #94A3B8;
    --cf-accent: #38BDF8;
    --cf-indigo: #818CF8;
    --cf-emerald: #10B981;
    --cf-amber: #F59E0B;
    --cf-rose: #F43F5E;
}

.stApp {
    background: radial-gradient(circle at 12% 8%, rgba(56, 189, 248, 0.08), transparent 35%),
                radial-gradient(circle at 88% 12%, rgba(129, 140, 248, 0.08), transparent 35%),
                var(--cf-bg);
    color: var(--cf-text);
    font-family: 'Inter', -apple-system, BlinkMacSystemFont, sans-serif;
}

[data-testid="stSidebar"] {
    background: linear-gradient(180deg, #0B1120 0%, #090D18 100%);
    border-right: 1px solid var(--cf-border);
}

code, pre, .stCodeBlock {
    font-family: 'JetBrains Mono', monospace !important;
}

.cf-hero {
    background: linear-gradient(135deg, rgba(14, 21, 37, 0.96), rgba(20, 30, 51, 0.92));
    border: 1px solid rgba(56, 189, 248, 0.22);
    border-radius: 14px;
    padding: 1.35rem 1.6rem;
    margin-bottom: 1.25rem;
    box-shadow: 0 10px 30px rgba(0, 0, 0, 0.28);
}

.cf-hero-title {
    font-size: 1.65rem;
    font-weight: 800;
    letter-spacing: -0.02em;
    background: linear-gradient(90deg, #F8FAFC 0%, #38BDF8 55%, #818CF8 100%);
    -webkit-background-clip: text;
    -webkit-text-fill-color: transparent;
    margin: 0;
}

.cf-hero-sub {
    color: var(--cf-muted);
    font-size: 0.94rem;
    margin-top: 0.35rem;
}

.cf-card {
    background: var(--cf-surface);
    border: 1px solid var(--cf-border);
    border-radius: 12px;
    padding: 1.05rem 1.2rem;
    margin-bottom: 0.9rem;
    transition: transform 0.22s cubic-bezier(0.22, 1, 0.36, 1), border-color 0.2s ease, box-shadow 0.22s ease;
    animation: cf-enter-up 0.28s cubic-bezier(0.22, 1, 0.36, 1) both;
}

.cf-card:hover {
    border-color: rgba(56, 189, 248, 0.38);
    transform: translateY(-2px);
    box-shadow: 0 8px 24px rgba(0, 0, 0, 0.24);
}

.cf-metric-card {
    background: linear-gradient(180deg, rgba(20, 30, 51, 0.85), rgba(14, 21, 37, 0.95));
    border: 1px solid var(--cf-border);
    border-radius: 12px;
    padding: 1rem 1.15rem;
    transition: transform 0.2s cubic-bezier(0.22, 1, 0.36, 1), border-color 0.2s ease;
    animation: cf-enter-up 0.26s cubic-bezier(0.22, 1, 0.36, 1) both;
}

.cf-metric-card:hover {
    transform: translateY(-2px);
    border-color: rgba(56, 189, 248, 0.35);
}

.stButton > button {
    transition: transform 0.16s cubic-bezier(0.22, 1, 0.36, 1), box-shadow 0.18s ease !important;
}

.stButton > button:hover {
    transform: translateY(-1px);
}

.stButton > button:active {
    transform: scale(0.98);
}

[data-baseweb="tab"] {
    transition: color 0.16s ease, transform 0.16s ease !important;
}

@keyframes cf-enter-up {
    from {
        opacity: 0.4;
        transform: translateY(8px);
    }
    to {
        opacity: 1;
        transform: translateY(0);
    }
}

@media (prefers-reduced-motion: reduce) {
    .cf-card,
    .cf-metric-card,
    .stButton > button,
    [data-baseweb="tab"] {
        animation: none !important;
        transition: none !important;
        transform: none !important;
    }
}

.cf-metric-label {
    color: var(--cf-muted);
    font-size: 0.78rem;
    font-weight: 600;
    text-transform: uppercase;
    letter-spacing: 0.05em;
}

.cf-metric-value {
    color: var(--cf-text);
    font-size: 1.85rem;
    font-weight: 800;
    margin-top: 0.25rem;
    line-height: 1.15;
}

.cf-metric-sub {
    color: var(--cf-muted);
    font-size: 0.78rem;
    margin-top: 0.3rem;
}

.cf-badge {
    display: inline-block;
    padding: 0.18rem 0.58rem;
    border-radius: 999px;
    font-size: 0.72rem;
    font-weight: 600;
    letter-spacing: 0.02em;
    border: 1px solid transparent;
    margin-right: 0.35rem;
}

.cf-badge-green { background: rgba(16, 185, 129, 0.14); color: #34D399; border-color: rgba(16, 185, 129, 0.35); }
.cf-badge-blue { background: rgba(56, 189, 248, 0.14); color: #38BDF8; border-color: rgba(56, 189, 248, 0.35); }
.cf-badge-indigo { background: rgba(129, 140, 248, 0.14); color: #A5B4FC; border-color: rgba(129, 140, 248, 0.35); }
.cf-badge-amber { background: rgba(245, 158, 11, 0.14); color: #FBBF24; border-color: rgba(245, 158, 11, 0.35); }
.cf-badge-rose { background: rgba(244, 63, 94, 0.14); color: #FB7185; border-color: rgba(244, 63, 94, 0.35); }

.cf-pipeline {
    display: grid;
    grid-template-columns: repeat(6, minmax(0, 1fr));
    gap: 0.55rem;
    margin: 0.65rem 0 1.25rem 0;
}

.cf-stage {
    background: var(--cf-surface);
    border: 1px solid var(--cf-border);
    border-radius: 10px;
    padding: 0.72rem 0.65rem;
    text-align: center;
}

.cf-stage-done {
    border-color: rgba(16, 185, 129, 0.45);
    background: linear-gradient(180deg, rgba(16, 185, 129, 0.12), rgba(14, 21, 37, 0.95));
}

.cf-stage-active {
    border-color: rgba(56, 189, 248, 0.55);
    background: linear-gradient(180deg, rgba(56, 189, 248, 0.12), rgba(14, 21, 37, 0.95));
}

.cf-stage-num {
    font-size: 0.7rem;
    color: var(--cf-muted);
    font-weight: 700;
    text-transform: uppercase;
}

.cf-stage-title {
    font-size: 0.84rem;
    font-weight: 700;
    color: var(--cf-text);
    margin-top: 0.2rem;
}

.cf-stage-status {
    font-size: 0.72rem;
    margin-top: 0.25rem;
}
</style>
"""


def inject_theme() -> None:
    st.markdown(CUSTOM_CSS, unsafe_allow_html=True)


def badge_html(label: str, tone: str = "blue") -> str:
    safe = html.escape(label)
    return f'<span class="cf-badge cf-badge-{tone}">{safe}</span>'


def render_metric_card(label: str, value: str, subtitle: str = "") -> None:
    st.markdown(
        f"""
        <div class="cf-metric-card">
            <div class="cf-metric-label">{html.escape(label)}</div>
            <div class="cf-metric-value">{html.escape(value)}</div>
            <div class="cf-metric-sub">{html.escape(subtitle)}</div>
        </div>
        """,
        unsafe_allow_html=True,
    )


def render_pipeline_bar(
    has_repo: bool,
    has_analysis: bool,
    has_challenges: bool,
    has_solution: bool,
    has_tests: bool,
    has_validation: bool,
) -> None:
    stages = [
        ("1. Repository", has_repo),
        ("2. Analysis", has_analysis),
        ("3. Challenges", has_challenges),
        ("4. Solution", has_solution),
        ("5. Tests", has_tests),
        ("6. Validation", has_validation),
    ]
    blocks: List[str] = []
    first_pending_marked = False
    for idx, (label, done) in enumerate(stages):
        if done:
            cls = "cf-stage cf-stage-done"
            status_text = '<span style="color:#34D399;">Ready</span>'
        elif not first_pending_marked:
            cls = "cf-stage cf-stage-active"
            status_text = '<span style="color:#38BDF8;">Next Step</span>'
            first_pending_marked = True
        else:
            cls = "cf-stage"
            status_text = '<span style="color:#64748B;">Pending</span>'

        step_num, step_name = label.split(". ", 1)
        blocks.append(
            f"""
            <div class="{cls}">
                <div class="cf-stage-num">Stage {html.escape(step_num)}</div>
                <div class="cf-stage-title">{html.escape(step_name)}</div>
                <div class="cf-stage-status">{status_text}</div>
            </div>
            """
        )

    st.markdown(f'<div class="cf-pipeline">{"".join(blocks)}</div>', unsafe_allow_html=True)
