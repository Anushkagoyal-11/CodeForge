"""Motion (motion.dev) interactive HTML/JS components for CodeForge."""

from __future__ import annotations

import json
from typing import Any, Dict, List

import streamlit.components.v1 as components


def render_motion_hero_and_kpis(stats: Dict[str, Any]) -> None:
    """Render the CodeForge hero banner and 4 KPI cards animated with Motion."""
    payload = json.dumps(
        {
            "repos": int(stats.get("repositories_analyzed", 0)),
            "challenges": int(stats.get("challenges_generated", 0)),
            "validated": int(stats.get("validated_solutions", 0)),
            "passRate": float(stats.get("test_pass_rate", 0.0)),
            "testsPassed": int(stats.get("total_tests_passed", 0)),
            "testsTotal": int(stats.get("total_tests_executed", 0)),
        }
    )

    html_doc = f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8" />
<style>
  @import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700;800&family=JetBrains+Mono:wght@500;600&display=swap');
  * {{ box-sizing: border-box; margin: 0; padding: 0; }}
  body {{
    background: transparent;
    color: #F1F5F9;
    font-family: 'Inter', -apple-system, BlinkMacSystemFont, sans-serif;
    overflow: hidden;
  }}
  .hero {{
    position: relative;
    background: linear-gradient(135deg, rgba(14, 21, 37, 0.96), rgba(20, 30, 51, 0.92));
    border: 1px solid rgba(56, 189, 248, 0.25);
    border-radius: 14px;
    padding: 20px 24px;
    margin-bottom: 14px;
    box-shadow: 0 12px 32px rgba(0, 0, 0, 0.28);
    overflow: hidden;
  }}
  .hero-glow {{
    position: absolute;
    inset: -40% auto auto 65%;
    width: 280px;
    height: 280px;
    border-radius: 50%;
    background: radial-gradient(circle, rgba(56, 189, 248, 0.16), transparent 70%);
    pointer-events: none;
  }}
  .hero-top {{
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 12px;
    flex-wrap: wrap;
  }}
  .hero-title {{
    font-size: 26px;
    font-weight: 800;
    letter-spacing: -0.025em;
    background: linear-gradient(90deg, #F8FAFC 0%, #38BDF8 55%, #818CF8 100%);
    -webkit-background-clip: text;
    -webkit-text-fill-color: transparent;
  }}
  .motion-pill {{
    font-family: 'JetBrains Mono', monospace;
    font-size: 11px;
    font-weight: 600;
    color: #38BDF8;
    background: rgba(56, 189, 248, 0.1);
    border: 1px solid rgba(56, 189, 248, 0.3);
    border-radius: 999px;
    padding: 4px 10px;
  }}
  .hero-sub {{
    color: #94A3B8;
    font-size: 13.5px;
    line-height: 1.5;
    margin-top: 6px;
    max-width: 820px;
  }}
  .kpi-grid {{
    display: grid;
    grid-template-columns: repeat(4, minmax(0, 1fr));
    gap: 12px;
  }}
  .kpi-card {{
    background: linear-gradient(180deg, rgba(20, 30, 51, 0.88), rgba(14, 21, 37, 0.96));
    border: 1px solid rgba(148, 163, 184, 0.18);
    border-radius: 12px;
    padding: 15px 16px;
    cursor: default;
    will-change: transform;
  }}
  .kpi-card:hover {{
    border-color: rgba(56, 189, 248, 0.42);
  }}
  .kpi-label {{
    color: #94A3B8;
    font-size: 11px;
    font-weight: 700;
    text-transform: uppercase;
    letter-spacing: 0.06em;
  }}
  .kpi-value {{
    color: #F8FAFC;
    font-size: 28px;
    font-weight: 800;
    margin-top: 6px;
    line-height: 1.1;
    font-variant-numeric: tabular-nums;
  }}
  .kpi-sub {{
    color: #94A3B8;
    font-size: 12px;
    margin-top: 6px;
  }}
  @media (max-width: 780px) {{
    .kpi-grid {{ grid-template-columns: repeat(2, minmax(0, 1fr)); }}
  }}
</style>
</head>
<body>
  <div class="hero" id="cf-hero">
    <div class="hero-glow" id="cf-glow"></div>
    <div class="hero-top">
      <div class="hero-title">CodeForge</div>
      <span class="motion-pill">AST + PYTEST + MOTION</span>
    </div>
    <div class="hero-sub">
      Turn Existing Codebases Into Validated Coding Challenges — automated AST analysis,
      specification synthesis, reference solutions, independent Pytest generation, and isolated verification.
    </div>
  </div>

  <div class="kpi-grid">
    <div class="kpi-card">
      <div class="kpi-label">Repositories Analyzed</div>
      <div class="kpi-value" id="val-repos">{int(stats.get("repositories_analyzed", 0))}</div>
      <div class="kpi-sub">Ingested &amp; AST-inspected</div>
    </div>
    <div class="kpi-card">
      <div class="kpi-label">Challenges Generated</div>
      <div class="kpi-value" id="val-challenges">{int(stats.get("challenges_generated", 0))}</div>
      <div class="kpi-sub">Codebase-grounded tasks</div>
    </div>
    <div class="kpi-card">
      <div class="kpi-label">Validated Solutions</div>
      <div class="kpi-value" id="val-validated">{int(stats.get("validated_solutions", 0))}</div>
      <div class="kpi-sub">Verified with Pytest</div>
    </div>
    <div class="kpi-card">
      <div class="kpi-label">Test Pass Rate</div>
      <div class="kpi-value" id="val-passrate">{float(stats.get("test_pass_rate", 0.0)):.1f}%</div>
      <div class="kpi-sub">{int(stats.get("total_tests_passed", 0))}/{int(stats.get("total_tests_executed", 0))} tests passing</div>
    </div>
  </div>

  <script type="module">
    const data = {payload};
    const reduced = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    if (!reduced) {{
      try {{
        const {{ animate, stagger, hover, spring }} = await import("https://cdn.jsdelivr.net/npm/motion@12/+esm");
        animate(
          "#cf-hero",
          {{ opacity: [0.6, 1], y: [8, 0] }},
          {{ duration: 0.28, ease: "easeOut" }}
        );
        animate(
          "#cf-glow",
          {{ scale: [0.92, 1.06, 0.92], opacity: [0.55, 0.9, 0.55] }},
          {{ duration: 6, repeat: Infinity, ease: "easeInOut" }}
        );
        animate(
          ".kpi-card",
          {{ opacity: [0.5, 1], y: [12, 0] }},
          {{ delay: stagger(0.055), type: "spring", visualDuration: 0.32, bounce: 0.12 }}
        );
        hover(".kpi-card", (el) => {{
          animate(el, {{ y: -3, scale: 1.015 }}, {{ duration: 0.18, ease: "easeOut" }});
          return () => animate(el, {{ y: 0, scale: 1 }}, {{ duration: 0.2, ease: "easeOut" }});
        }});

        const countUp = (selector, target, suffix = "", decimals = 0) => {{
          const el = document.querySelector(selector);
          if (!el || target <= 0) return;
          animate(0, target, {{
            duration: 0.55,
            ease: "easeOut",
            onUpdate: (latest) => {{
              el.textContent = latest.toFixed(decimals) + suffix;
            }},
          }});
        }};
        countUp("#val-repos", data.repos);
        countUp("#val-challenges", data.challenges);
        countUp("#val-validated", data.validated);
        countUp("#val-passrate", data.passRate, "%", 1);
      }} catch (_err) {{
        // Graceful fallback: static values are already rendered.
      }}
    }}
  </script>
</body>
</html>
"""
    components.html(html_doc, height=232, scrolling=False)


def render_motion_pipeline(
    has_repo: bool,
    has_analysis: bool,
    has_challenges: bool,
    has_solution: bool,
    has_tests: bool,
    has_validation: bool,
) -> None:
    """Render the 6-stage CodeForge pipeline with Motion stagger & spring progress."""
    flags = [has_repo, has_analysis, has_challenges, has_solution, has_tests, has_validation]
    completed_count = sum(1 for f in flags if f)
    progress_ratio = completed_count / 6.0

    stages_meta = [
        ("Stage 1", "Repository", "Ingest & scrub"),
        ("Stage 2", "Analysis", "Python AST scan"),
        ("Stage 3", "Challenges", "Task synthesis"),
        ("Stage 4", "Solution", "Reference patch"),
        ("Stage 5", "Tests", "Pytest suite"),
        ("Stage 6", "Validation", "Isolated run"),
    ]

    cards_html: List[str] = []
    first_pending_marked = False
    for idx, (num, title, subtitle) in enumerate(stages_meta):
        done = flags[idx]
        if done:
            cls = "stage stage-done"
            status_text = "Ready"
        elif not first_pending_marked:
            cls = "stage stage-active"
            status_text = "Next Step"
            first_pending_marked = True
        else:
            cls = "stage"
            status_text = "Pending"

        cards_html.append(
            f"""
            <div class="{cls}">
              <div class="stage-top">
                <span class="stage-num">{num}</span>
                <span class="stage-dot"></span>
              </div>
              <div class="stage-title">{title}</div>
              <div class="stage-sub">{subtitle}</div>
              <div class="stage-status">{status_text}</div>
            </div>
            """
        )

    html_doc = f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8" />
<style>
  @import url('https://fonts.googleapis.com/css2?family=Inter:wght@500;600;700&display=swap');
  * {{ box-sizing: border-box; margin: 0; padding: 0; }}
  body {{
    background: transparent;
    color: #F1F5F9;
    font-family: 'Inter', -apple-system, BlinkMacSystemFont, sans-serif;
    overflow: hidden;
  }}
  .track-wrap {{
    position: relative;
    height: 4px;
    background: rgba(148, 163, 184, 0.14);
    border-radius: 999px;
    margin-bottom: 12px;
    overflow: hidden;
  }}
  .track-fill {{
    height: 100%;
    width: 100%;
    transform-origin: left center;
    transform: scaleX({progress_ratio:.4f});
    background: linear-gradient(90deg, #10B981, #38BDF8, #818CF8);
    border-radius: 999px;
  }}
  .grid {{
    display: grid;
    grid-template-columns: repeat(6, minmax(0, 1fr));
    gap: 10px;
  }}
  .stage {{
    background: #0E1525;
    border: 1px solid rgba(148, 163, 184, 0.16);
    border-radius: 11px;
    padding: 11px 10px;
    user-select: none;
  }}
  .stage-done {{
    border-color: rgba(16, 185, 129, 0.48);
    background: linear-gradient(180deg, rgba(16, 185, 129, 0.13), rgba(14, 21, 37, 0.96));
  }}
  .stage-active {{
    border-color: rgba(56, 189, 248, 0.55);
    background: linear-gradient(180deg, rgba(56, 189, 248, 0.13), rgba(14, 21, 37, 0.96));
  }}
  .stage-top {{
    display: flex;
    justify-content: space-between;
    align-items: center;
  }}
  .stage-num {{
    font-size: 10px;
    font-weight: 700;
    color: #94A3B8;
    text-transform: uppercase;
    letter-spacing: 0.05em;
  }}
  .stage-dot {{
    width: 7px;
    height: 7px;
    border-radius: 50%;
    background: #475569;
  }}
  .stage-done .stage-dot {{ background: #34D399; box-shadow: 0 0 8px rgba(52, 211, 153, 0.7); }}
  .stage-active .stage-dot {{ background: #38BDF8; box-shadow: 0 0 8px rgba(56, 189, 248, 0.75); }}
  .stage-title {{
    font-size: 13.5px;
    font-weight: 700;
    color: #F8FAFC;
    margin-top: 5px;
  }}
  .stage-sub {{
    font-size: 11px;
    color: #94A3B8;
    margin-top: 2px;
  }}
  .stage-status {{
    font-size: 11px;
    font-weight: 600;
    margin-top: 7px;
    color: #64748B;
  }}
  .stage-done .stage-status {{ color: #34D399; }}
  .stage-active .stage-status {{ color: #38BDF8; }}
  @media (max-width: 780px) {{
    .grid {{ grid-template-columns: repeat(3, minmax(0, 1fr)); }}
  }}
</style>
</head>
<body>
  <div class="track-wrap"><div class="track-fill" id="pipeline-fill"></div></div>
  <div class="grid">{"".join(cards_html)}</div>

  <script type="module">
    const reduced = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    if (!reduced) {{
      try {{
        const {{ animate, stagger, hover, press }} = await import("https://cdn.jsdelivr.net/npm/motion@12/+esm");
        animate(
          "#pipeline-fill",
          {{ scaleX: [0, {progress_ratio:.4f}] }},
          {{ type: "spring", visualDuration: 0.45, bounce: 0.08 }}
        );
        animate(
          ".stage",
          {{ opacity: [0.55, 1], y: [10, 0] }},
          {{ delay: stagger(0.045), type: "spring", visualDuration: 0.3, bounce: 0.12 }}
        );
        animate(
          ".stage-active .stage-dot",
          {{ scale: [1, 1.35, 1], opacity: [0.75, 1, 0.75] }},
          {{ duration: 1.8, repeat: Infinity, ease: "easeInOut" }}
        );
        hover(".stage", (el) => {{
          animate(el, {{ y: -2, scale: 1.02 }}, {{ duration: 0.16, ease: "easeOut" }});
          return () => animate(el, {{ y: 0, scale: 1 }}, {{ duration: 0.18, ease: "easeOut" }});
        }});
        press(".stage", (el) => {{
          animate(el, {{ scale: 0.98 }}, {{ duration: 0.1 }});
          return () => animate(el, {{ scale: 1 }}, {{ duration: 0.15 }});
        }});
      }} catch (_err) {{
        // Graceful fallback
      }}
    }}
  </script>
</body>
</html>
"""
    components.html(html_doc, height=132, scrolling=False)


def render_motion_quality_panel(quality_dict: Dict[str, Any]) -> None:
    """Render an animated 6-dimension quality score breakdown powered by Motion."""
    total_score = float(quality_dict.get("total_score", 0.0))
    grade = str(quality_dict.get("grade", "C"))
    breakdown = quality_dict.get("breakdown", {})

    bars_html: List[str] = []
    ratios: List[float] = []
    for key, val in breakdown.items():
        score = float(val.get("score", 0))
        maximum = float(val.get("max", 1))
        ratio = max(0.0, min(1.0, score / maximum if maximum else 0.0))
        ratios.append(ratio)
        label = key.replace("_", " ").title()
        bars_html.append(
            f"""
            <div class="dim-row">
              <div class="dim-head">
                <span class="dim-name">{label}</span>
                <span class="dim-score">{score:.1f} / {maximum:.0f}</span>
              </div>
              <div class="dim-track">
                <div class="dim-fill" data-ratio="{ratio:.4f}" style="transform: scaleX({ratio:.4f});"></div>
              </div>
            </div>
            """
        )

    ratios_json = json.dumps(ratios)
    ring_color = "#10B981" if total_score >= 85 else ("#38BDF8" if total_score >= 70 else "#F59E0B")

    html_doc = f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8" />
<style>
  @import url('https://fonts.googleapis.com/css2?family=Inter:wght@500;600;700;800&display=swap');
  * {{ box-sizing: border-box; margin: 0; padding: 0; }}
  body {{
    background: transparent;
    color: #F1F5F9;
    font-family: 'Inter', -apple-system, BlinkMacSystemFont, sans-serif;
    overflow: hidden;
  }}
  .wrap {{
    display: grid;
    grid-template-columns: 200px 1fr;
    gap: 16px;
    background: #0E1525;
    border: 1px solid rgba(148, 163, 184, 0.18);
    border-radius: 12px;
    padding: 16px 18px;
  }}
  .score-box {{
    display: flex;
    flex-direction: column;
    align-items: center;
    justify-content: center;
    border-right: 1px solid rgba(148, 163, 184, 0.14);
    padding-right: 14px;
  }}
  .score-num {{
    font-size: 36px;
    font-weight: 800;
    color: {ring_color};
    font-variant-numeric: tabular-nums;
  }}
  .score-sub {{
    font-size: 12px;
    color: #94A3B8;
    margin-top: 4px;
  }}
  .grade-pill {{
    margin-top: 8px;
    font-size: 12px;
    font-weight: 700;
    padding: 3px 10px;
    border-radius: 999px;
    background: rgba(56, 189, 248, 0.12);
    border: 1px solid rgba(56, 189, 248, 0.3);
    color: #38BDF8;
  }}
  .dims {{
    display: flex;
    flex-direction: column;
    gap: 9px;
    justify-content: center;
  }}
  .dim-head {{
    display: flex;
    justify-content: space-between;
    font-size: 12px;
    margin-bottom: 4px;
  }}
  .dim-name {{ color: #E2E8F0; font-weight: 600; }}
  .dim-score {{ color: #94A3B8; font-variant-numeric: tabular-nums; }}
  .dim-track {{
    height: 7px;
    border-radius: 999px;
    background: rgba(148, 163, 184, 0.15);
    overflow: hidden;
  }}
  .dim-fill {{
    height: 100%;
    width: 100%;
    transform-origin: left center;
    background: linear-gradient(90deg, #38BDF8, #818CF8);
    border-radius: 999px;
  }}
</style>
</head>
<body>
  <div class="wrap">
    <div class="score-box">
      <div class="score-num" id="q-score">{total_score:.1f}</div>
      <div class="score-sub">out of 100</div>
      <div class="grade-pill">Grade {grade}</div>
    </div>
    <div class="dims">{"".join(bars_html)}</div>
  </div>

  <script type="module">
    const ratios = {ratios_json};
    const reduced = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    if (!reduced) {{
      try {{
        const {{ animate, stagger }} = await import("https://cdn.jsdelivr.net/npm/motion@12/+esm");
        const scoreEl = document.querySelector("#q-score");
        if (scoreEl) {{
          animate(0, {total_score:.2f}, {{
            duration: 0.6,
            ease: "easeOut",
            onUpdate: (v) => {{ scoreEl.textContent = v.toFixed(1); }},
          }});
        }}
        const fills = document.querySelectorAll(".dim-fill");
        fills.forEach((el, idx) => {{
          const target = ratios[idx] ?? 0;
          animate(
            el,
            {{ scaleX: [0, target] }},
            {{ delay: idx * 0.055, type: "spring", visualDuration: 0.4, bounce: 0.1 }}
          );
        }});
      }} catch (_err) {{
        // Graceful fallback
      }}
    }}
  </script>
</body>
</html>
"""
    components.html(html_doc, height=235, scrolling=False)
