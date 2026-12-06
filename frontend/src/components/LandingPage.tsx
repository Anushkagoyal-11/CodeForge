import React, { useRef, useState } from "react";
import { AnimatePresence, motion, useScroll, useTransform } from "motion/react";
import { ArrowRight, CheckCircle2, ChevronRight, FileCode2, GitBranch, ShieldCheck, Terminal } from "lucide-react";
import type { DashboardPayload } from "../types";
import { AnimatedPipeline, CodeForgeMark, RichInlineText, SectionReveal } from "./Common";

const APPLE_EASE: [number, number, number, number] = [0.22, 1, 0.36, 1];

interface LandingPageProps {
  dashboard: DashboardPayload | null;
  onLaunch: (tab?: "overview" | "repositories" | "studio" | "solutions" | "validation" | "benchmarks" | "history") => void;
}

export function LandingPage({ dashboard, onLaunch }: LandingPageProps) {
  const heroShowcaseRef = useRef<HTMLDivElement>(null);
  const { scrollYProgress } = useScroll({
    target: heroShowcaseRef,
    offset: ["start end", "center center"],
  });
  const showcaseY = useTransform(scrollYProgress, [0, 1], [28, 0]);
  const showcaseScale = useTransform(scrollYProgress, [0, 1], [0.975, 1]);

  const [proofTab, setProofTab] = useState<"solution" | "tests" | "validation">("solution");

  const stats = dashboard?.stats;
  const latestAnalysis = dashboard?.latest_analysis ?? null;
  const latestBundle = dashboard?.latest_bundle;
  const sampleChallenge = dashboard?.recent_challenges?.[0]?.challenge;
  const sampleQuality = dashboard?.recent_challenges?.[0]?.quality;
  const sampleValidation =
    dashboard?.recent_challenges?.[0]?.validation ?? dashboard?.latest_validations?.[0]?.report;
  const latestBench = dashboard?.latest_benchmark;

  const showcaseRepoName = latestAnalysis?.repo_name ?? "No repository loaded yet";
  const showcaseTreeSnippet = latestAnalysis
    ? latestAnalysis.directory_tree.split("\n").slice(0, 7).join("\n")
    : `Upload a .zip archive or paste\na public github.com URL to\ninspect your codebase AST.`;

  const previewModules = latestAnalysis
    ? latestAnalysis.modules
        .filter((m) => !m.is_test && (m.classes.length > 0 || m.functions.length > 0))
        .slice(0, 3)
        .map((m) => {
          const syms = [
            ...m.classes.map((c) => c.name),
            ...m.functions.map((f) => f.name),
          ].slice(0, 4);
          return {
            file: m.path,
            symbols: syms.length ? syms.join(", ") : `${m.lines} lines`,
            note: `${m.lines} lines · ${m.classes.length} class(es), ${m.functions.length} fn(s)`,
          };
        })
    : [];

  const diversityPct = latestBench ? `${(latestBench.diversity_score * 100).toFixed(1)}%` : "—";
  const uniquenessLabel = latestBench
    ? `${latestBench.unique_count} / ${latestBench.generated_count}`
    : "—";
  const repeatabilityPct = latestBench
    ? `${(latestBench.repeatability_match_rate * 100).toFixed(0)}%`
    : "—";
  const qualityScore = sampleQuality ? `${sampleQuality.total_score.toFixed(1)}` : "—";

  return (
    <div style={{ background: "#FFFFFF", color: "#1D1D1F" }}>
      {/* Minimal Sticky Top Navigation */}
      <header className="cf-nav">
        <div className="cf-nav-inner">
          <button
            type="button"
            className="cf-wordmark"
            onClick={() => window.scrollTo({ top: 0, behavior: "smooth" })}
          >
            <CodeForgeMark size={20} />
            <span>CodeForge</span>
          </button>

          <nav className="cf-nav-links" aria-label="Primary">
            <a className="cf-nav-link" href="#product">
              Product
            </a>
            <a className="cf-nav-link" href="#how-it-works">
              How it works
            </a>
            <a className="cf-nav-link" href="#capabilities">
              Capabilities
            </a>
            <a className="cf-nav-link" href="#benchmarks">
              Benchmarks
            </a>
          </nav>

          <button
            type="button"
            className="cf-btn-primary cf-btn-sm"
            onClick={() => onLaunch("overview")}
          >
            Launch CodeForge
          </button>
        </div>
      </header>

      {/* Hero Section */}
      <section style={{ padding: "88px 0 96px" }}>
        <div className="cf-container" style={{ textAlign: "center" }}>
          <motion.div
            initial={{ opacity: 0, y: 12 }}
            animate={{ opacity: 1, y: 0 }}
            transition={{ duration: 0.5, ease: APPLE_EASE }}
            className="cf-eyebrow"
          >
            THE NEXT GENERATION OF CODING CHALLENGES
          </motion.div>

          <motion.h1
            initial={{ opacity: 0, y: 12 }}
            animate={{ opacity: 1, y: 0 }}
            transition={{ duration: 0.45, delay: 0.04, ease: APPLE_EASE }}
            className="cf-hero-title"
          >
            Your codebase.
            <br />
            A world of challenges.
          </motion.h1>

          <motion.p
            initial={{ opacity: 0, y: 10 }}
            animate={{ opacity: 1, y: 0 }}
            transition={{ duration: 0.45, delay: 0.08, ease: APPLE_EASE }}
            className="cf-hero-subtitle"
          >
            Transform existing software projects into realistic engineering challenges, complete
            with working solutions, automated tests and measurable validation.
          </motion.p>

          <motion.div
            initial={{ opacity: 0, y: 8 }}
            animate={{ opacity: 1, y: 0 }}
            transition={{ duration: 0.42, delay: 0.12, ease: APPLE_EASE }}
            style={{
              display: "flex",
              alignItems: "center",
              justifyContent: "center",
              gap: 24,
              marginTop: 32,
              flexWrap: "wrap",
            }}
          >
            <button
              type="button"
              className="cf-btn-primary"
              onClick={() => onLaunch("studio")}
            >
              Start Creating
              <ArrowRight size={16} />
            </button>
            <a className="cf-link-btn" href="#product">
              Explore the platform
              <ChevronRight size={16} />
            </a>
          </motion.div>

          {/* Product Interface Showcase */}
          <motion.div
            ref={heroShowcaseRef}
            style={{ y: showcaseY, scale: showcaseScale, marginTop: 64 }}
          >
            <div
              className="cf-surface"
              style={{
                textAlign: "left",
                overflow: "hidden",
                background: "#FFFFFF",
              }}
            >
              {/* Window Top Bar */}
              <div
                style={{
                  display: "flex",
                  alignItems: "center",
                  justifyContent: "space-between",
                  padding: "14px 22px",
                  background: "#F5F5F7",
                  borderBottom: "1px solid #E8E8ED",
                  fontSize: 12.5,
                  color: "#6E6E73",
                }}
              >
                <div style={{ display: "flex", alignItems: "center", gap: 10 }}>
                  <CodeForgeMark size={16} />
                  <span style={{ fontWeight: 600, color: "#1D1D1F" }}>CodeForge Studio</span>
                  <span>/</span>
                  <span className="mono">
                    {sampleChallenge
                      ? sampleChallenge.target_module
                      : latestAnalysis?.important_files?.[0] ?? "repository"}
                  </span>
                </div>
                <div style={{ display: "flex", alignItems: "center", gap: 10 }}>
                  <span className="cf-pill cf-pill-success">
                    <CheckCircle2 size={12} />
                    {sampleValidation
                      ? `${sampleValidation.passed_tests}/${sampleValidation.total_tests} Pytest Passed`
                      : "Ready for validation"}
                  </span>
                  <span className="cf-pill">Quality {qualityScore}/100</span>
                </div>
              </div>

              {/* Showcase 3-Column Product Surface */}
              <div
                style={{
                  display: "grid",
                  gridTemplateColumns: "repeat(auto-fit, minmax(260px, 1fr))",
                }}
              >
                <div
                  style={{
                    padding: "24px 26px",
                    borderRight: "1px solid #E8E8ED",
                  }}
                >
                  <div
                    style={{
                      fontSize: 11,
                      fontWeight: 600,
                      letterSpacing: "0.06em",
                      textTransform: "uppercase",
                      color: "#86868B",
                    }}
                  >
                    1 · AST Repository Analysis
                  </div>
                  <div
                    style={{
                      fontSize: 17,
                      fontWeight: 600,
                      marginTop: 8,
                      letterSpacing: "-0.015em",
                    }}
                  >
                    Python AST &amp; Dependency Graph
                  </div>
                  <pre
                    className="cf-code-block"
                    style={{ marginTop: 14, fontSize: 11.2, padding: "14px 14px", lineHeight: 1.6 }}
                  >
                    {showcaseTreeSnippet}
                  </pre>
                </div>

                <div
                  style={{
                    padding: "24px 26px",
                    borderRight: "1px solid #E8E8ED",
                  }}
                >
                  <div
                    style={{
                      fontSize: 11,
                      fontWeight: 600,
                      letterSpacing: "0.06em",
                      textTransform: "uppercase",
                      color: "#86868B",
                    }}
                  >
                    2 · Generated Engineering Task
                  </div>
                  <div
                    style={{
                      fontSize: 17,
                      fontWeight: 600,
                      marginTop: 8,
                      letterSpacing: "-0.015em",
                    }}
                  >
                    {sampleChallenge ? (
                      <RichInlineText text={sampleChallenge.title} />
                    ) : (
                      "Build Fault-Tolerant Batch Runner for TaskScheduler"
                    )}
                  </div>
                  <p
                    style={{
                      fontSize: 13.5,
                      color: "#6E6E73",
                      lineHeight: 1.55,
                      marginTop: 10,
                    }}
                  >
                    {sampleChallenge ? (
                      <RichInlineText
                        text={sampleChallenge.problem_description.slice(0, 155) + "…"}
                      />
                    ) : (
                      "Execute bulk task transitions safely with configurable retries, per-item failure isolation, and strict input validation."
                    )}
                  </p>
                  <div style={{ display: "flex", gap: 8, marginTop: 14, flexWrap: "wrap" }}>
                    <span className="cf-pill cf-pill-accent">
                      {sampleChallenge?.difficulty_level ?? "Intermediate"}
                    </span>
                    <span className="cf-pill">
                      {sampleChallenge?.estimated_completion_time ?? "45–60 min"}
                    </span>
                  </div>
                </div>

                <div style={{ padding: "24px 26px" }}>
                  <div
                    style={{
                      fontSize: 11,
                      fontWeight: 600,
                      letterSpacing: "0.06em",
                      textTransform: "uppercase",
                      color: "#86868B",
                    }}
                  >
                    3 · Isolated Pytest Proof
                  </div>
                  <div
                    style={{
                      fontSize: 17,
                      fontWeight: 600,
                      marginTop: 8,
                      letterSpacing: "-0.015em",
                    }}
                  >
                    Verified on Temp Copy
                  </div>
                  <div className="cf-terminal" style={{ marginTop: 14 }}>
                    <div
                      className="cf-terminal-body"
                      style={{ padding: "12px 14px", fontSize: 11.2, whiteSpace: "pre" }}
                    >
                      {sampleValidation?.raw_output
                        ? sampleValidation.raw_output.split("\n").slice(-6).join("\n")
                        : `Select a challenge and run\nisolated Pytest validation\nin the Workspace.`}
                    </div>
                  </div>
                </div>
              </div>
            </div>
          </motion.div>
        </div>
      </section>

      {/* Pipeline Overview Band */}
      <section id="how-it-works" className="cf-section-alt" style={{ padding: "72px 0" }}>
        <div className="cf-container">
          <SectionReveal>
            <div
              style={{
                display: "flex",
                justifyContent: "space-between",
                alignItems: "flex-end",
                gap: 24,
                marginBottom: 28,
                flexWrap: "wrap",
              }}
            >
              <div>
                <div className="cf-eyebrow">End-to-End Pipeline</div>
                <h2
                  style={{
                    fontSize: 28,
                    fontWeight: 600,
                    letterSpacing: "-0.025em",
                    margin: 0,
                  }}
                >
                  From raw repository to verified proof.
                </h2>
              </div>
              <button
                type="button"
                className="cf-link-btn"
                style={{ fontSize: 14 }}
                onClick={() => onLaunch("repositories")}
              >
                Try with a repository
                <ChevronRight size={15} />
              </button>
            </div>
            <AnimatedPipeline
              stages={[
                { key: "repo", label: "Repository", detail: "ZIP or GitHub URL", done: true },
                { key: "ast", label: "Analysis", detail: "AST & dependencies", done: true },
                { key: "chg", label: "Challenge", detail: "Repo-grounded spec", done: true },
                { key: "sol", label: "Solution", detail: "Clean patch & diff", done: true },
                { key: "tst", label: "Tests", detail: "5-category Pytest", done: true },
                { key: "val", label: "Validation", detail: "Isolated execution", done: true },
              ]}
            />
          </SectionReveal>
        </div>
      </section>

      {/* Story Section 1: Start with real software */}
      <section id="product" className="cf-section">
        <div className="cf-container">
          <div
            style={{
              display: "grid",
              gridTemplateColumns: "repeat(auto-fit, minmax(320px, 1fr))",
              gap: 56,
              alignItems: "center",
            }}
          >
            <SectionReveal>
              <div className="cf-eyebrow">01 · Repository Intelligence</div>
              <h2 className="cf-story-heading">Start with real software.</h2>
              <p className="cf-story-copy">
                Upload a ZIP archive or paste any public GitHub URL. CodeForge strips build caches,
                scrubs secrets and environment files, parses Python ASTs, and maps every module,
                class, function signature, and existing test suite.
              </p>
              <div style={{ display: "flex", gap: 20, marginTop: 28, flexWrap: "wrap" }}>
                <div>
                  <div style={{ fontSize: 28, fontWeight: 600, letterSpacing: "-0.02em" }}>
                    {stats ? stats.repositories_analyzed : 1}
                  </div>
                  <div style={{ fontSize: 13, color: "#6E6E73" }}>Repositories analyzed</div>
                </div>
                <div style={{ width: 1, background: "#E8E8ED" }} />
                <div>
                  <div style={{ fontSize: 28, fontWeight: 600, letterSpacing: "-0.02em" }}>
                    AST + ZipSlip
                  </div>
                  <div style={{ fontSize: 13, color: "#6E6E73" }}>Safe static inspection</div>
                </div>
              </div>
            </SectionReveal>

            <SectionReveal delay={0.1}>
              <div className="cf-surface" style={{ padding: 26 }}>
                <div
                  style={{
                    display: "flex",
                    alignItems: "center",
                    justifyContent: "space-between",
                    paddingBottom: 14,
                    borderBottom: "1px solid #E8E8ED",
                  }}
                >
                  <div style={{ display: "flex", alignItems: "center", gap: 8, fontWeight: 600 }}>
                    <GitBranch size={16} color="#0071E3" />
                    <span>{showcaseRepoName}</span>
                  </div>
                  <span className="cf-pill">
                    {latestAnalysis
                      ? `${latestAnalysis.primary_language} · ${latestAnalysis.total_files} files`
                      : "ZIP / GitHub"}
                  </span>
                </div>

                <div style={{ display: "grid", gap: 10, marginTop: 16 }}>
                  {previewModules.length > 0 ? (
                    previewModules.map((item) => (
                      <div
                        key={item.file}
                        style={{
                          background: "#F5F5F7",
                          borderRadius: 12,
                          padding: "13px 15px",
                        }}
                      >
                        <div
                          className="mono"
                          style={{ fontSize: 12.5, fontWeight: 600, color: "#1D1D1F" }}
                        >
                          {item.file}
                        </div>
                        <div style={{ fontSize: 12.5, color: "#6E6E73", marginTop: 4 }}>
                          {item.symbols}
                        </div>
                        <div style={{ fontSize: 12, color: "#0071E3", marginTop: 5, fontWeight: 500 }}>
                          {item.note}
                        </div>
                      </div>
                    ))
                  ) : (
                    <div
                      style={{
                        background: "#F5F5F7",
                        borderRadius: 12,
                        padding: "18px 16px",
                        fontSize: 13.5,
                        color: "#6E6E73",
                      }}
                    >
                      Upload a repository ZIP or clone a public GitHub URL in <strong>Repositories</strong> to inspect its AST structure here.
                    </div>
                  )}
                </div>
              </div>
            </SectionReveal>
          </div>
        </div>
      </section>

      {/* Story Section 2: Turn complexity into challenges */}
      <section id="capabilities" className="cf-section cf-section-alt">
        <div className="cf-container">
          <div
            style={{
              display: "grid",
              gridTemplateColumns: "repeat(auto-fit, minmax(320px, 1fr))",
              gap: 56,
              alignItems: "center",
            }}
          >
            <SectionReveal delay={0.08}>
              <div className="cf-surface" style={{ padding: 28 }}>
                <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
                  <span className="cf-pill cf-pill-accent">
                    {sampleChallenge?.difficulty_level ?? "Intermediate"}
                  </span>
                  <span style={{ fontSize: 12.5, color: "#6E6E73" }}>
                    {sampleChallenge?.estimated_completion_time ?? "45–60 minutes"}
                  </span>
                </div>
                <h3
                  style={{
                    fontSize: 21,
                    fontWeight: 600,
                    letterSpacing: "-0.02em",
                    margin: "14px 0 10px",
                  }}
                >
                  {sampleChallenge ? (
                    <RichInlineText text={sampleChallenge.title} />
                  ) : (
                    "Generate repo-grounded engineering tasks"
                  )}
                </h3>
                <p style={{ fontSize: 14, color: "#6E6E73", lineHeight: 1.6, margin: 0 }}>
                  {sampleChallenge ? (
                    <RichInlineText text={sampleChallenge.problem_description} />
                  ) : (
                    "Every challenge references actual files, classes, and functions discovered in your codebase."
                  )}
                </p>

                <hr className="cf-divider" style={{ margin: "18px 0" }} />

                <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: 16 }}>
                  <div>
                    <div style={{ fontSize: 11.5, fontWeight: 600, color: "#86868B", textTransform: "uppercase" }}>
                      Requirements
                    </div>
                    <ul style={{ margin: "8px 0 0", paddingLeft: 16, fontSize: 12.5, color: "#1D1D1F", lineHeight: 1.6 }}>
                      {(sampleChallenge?.technical_requirements.slice(0, 3) ?? [
                        "Concrete module & symbol targets",
                        "Strict input & error contracts",
                        "Zero regressions on existing tests",
                      ]).map((req, i) => (
                        <li key={i}>
                          <RichInlineText text={req} />
                        </li>
                      ))}
                    </ul>
                  </div>
                  <div>
                    <div style={{ fontSize: 11.5, fontWeight: 600, color: "#86868B", textTransform: "uppercase" }}>
                      Edge Cases
                    </div>
                    <ul style={{ margin: "8px 0 0", paddingLeft: 16, fontSize: 12.5, color: "#1D1D1F", lineHeight: 1.6 }}>
                      {(sampleChallenge?.edge_cases.slice(0, 3) ?? [
                        "Boundary & empty inputs",
                        "Invalid type rejection",
                        "Exception propagation",
                      ]).map((ec, i) => (
                        <li key={i}>
                          <RichInlineText text={ec} />
                        </li>
                      ))}
                    </ul>
                  </div>
                </div>
              </div>
            </SectionReveal>

            <SectionReveal>
              <div className="cf-eyebrow">02 · Challenge Synthesis</div>
              <h2 className="cf-story-heading">Turn complexity into challenges.</h2>
              <p className="cf-story-copy">
                No generic algorithm puzzles. Every task is grounded in real modules, business
                context, acceptance criteria, and edge cases — synthesized via OpenAI or a
                deterministic AST-driven fallback when offline.
              </p>
              <div style={{ marginTop: 26 }}>
                <button
                  type="button"
                  className="cf-link-btn"
                  onClick={() => onLaunch("studio")}
                >
                  Open Challenge Studio
                  <ChevronRight size={16} />
                </button>
              </div>
            </SectionReveal>
          </div>
        </div>
      </section>

      {/* Story Section 3: Solutions. Tests. Proof. */}
      <section className="cf-section">
        <div className="cf-container">
          <SectionReveal style={{ textAlign: "center", maxWidth: 680, margin: "0 auto" }}>
            <div className="cf-eyebrow">03 · Automated Verification</div>
            <h2 className="cf-story-heading">Solutions. Tests. Proof.</h2>
            <p className="cf-story-copy" style={{ margin: "16px auto 0" }}>
              CodeForge writes a working reference implementation, generates an independent
              five-category Pytest suite, and verifies both new and existing tests inside an isolated
              copy.
            </p>
          </SectionReveal>

          <SectionReveal delay={0.1} style={{ marginTop: 44 }}>
            <div className="cf-surface" style={{ maxWidth: 920, margin: "0 auto", overflow: "hidden" }}>
              {/* Interactive Tab Header */}
              <div
                style={{
                  display: "flex",
                  alignItems: "center",
                  justifyContent: "space-between",
                  padding: "14px 20px",
                  background: "#F5F5F7",
                  borderBottom: "1px solid #E8E8ED",
                  flexWrap: "wrap",
                  gap: 12,
                }}
              >
                <div style={{ display: "flex", gap: 6 }}>
                  {(
                    [
                      { id: "solution", label: "Reference Solution", icon: FileCode2 },
                      { id: "tests", label: "Automated Pytest", icon: ShieldCheck },
                      { id: "validation", label: "Isolated Validation", icon: Terminal },
                    ] as const
                  ).map((tab) => {
                    const active = proofTab === tab.id;
                    const Icon = tab.icon;
                    return (
                      <button
                        key={tab.id}
                        type="button"
                        onClick={() => setProofTab(tab.id)}
                        style={{
                          position: "relative",
                          display: "inline-flex",
                          alignItems: "center",
                          gap: 7,
                          padding: "7px 14px",
                          borderRadius: 999,
                          border: "none",
                          background: "transparent",
                          color: active ? "#1D1D1F" : "#6E6E73",
                          fontSize: 13,
                          fontWeight: 500,
                          cursor: "pointer",
                        }}
                      >
                        {active && (
                          <motion.span
                            layoutId="landing-proof-tab"
                            transition={{ duration: 0.28, ease: APPLE_EASE }}
                            style={{
                              position: "absolute",
                              inset: 0,
                              borderRadius: 999,
                              background: "#FFFFFF",
                              border: "1px solid #D2D2D7",
                              zIndex: 0,
                            }}
                          />
                        )}
                        <span style={{ position: "relative", zIndex: 1, display: "inline-flex", alignItems: "center", gap: 6 }}>
                          <Icon size={14} />
                          {tab.label}
                        </span>
                      </button>
                    );
                  })}
                </div>
                <span className="cf-pill cf-pill-success">Original repository untouched</span>
              </div>

              {/* Animated Tab Body */}
              <div style={{ padding: 24 }}>
                <AnimatePresence mode="wait">
                  {proofTab === "solution" && (
                    <motion.div
                      key="solution"
                      initial={{ opacity: 0, y: 6 }}
                      animate={{ opacity: 1, y: 0 }}
                      exit={{ opacity: 0, y: -6 }}
                      transition={{ duration: 0.22, ease: APPLE_EASE }}
                    >
                      <pre className="cf-code-block">
                        {latestBundle?.solution?.file_changes?.[0]?.content
                          ? latestBundle.solution.file_changes[0].content.split("\n").slice(0, 16).join("\n")
                          : `# Generate a reference implementation in Solutions\n# to inspect the full working patch and unified diff here.`}
                      </pre>
                    </motion.div>
                  )}

                  {proofTab === "tests" && (
                    <motion.div
                      key="tests"
                      initial={{ opacity: 0, y: 6 }}
                      animate={{ opacity: 1, y: 0 }}
                      exit={{ opacity: 0, y: -6 }}
                      transition={{ duration: 0.22, ease: APPLE_EASE }}
                    >
                      <pre className="cf-code-block">
                        {latestBundle?.test_suite?.test_code
                          ? latestBundle.test_suite.test_code.split("\n").slice(0, 16).join("\n")
                          : `# Generate an automated Pytest suite in Validation\n# covering normal, edge, invalid, error, and regression tests.`}
                      </pre>
                    </motion.div>
                  )}

                  {proofTab === "validation" && (
                    <motion.div
                      key="validation"
                      initial={{ opacity: 0, y: 6 }}
                      animate={{ opacity: 1, y: 0 }}
                      exit={{ opacity: 0, y: -6 }}
                      transition={{ duration: 0.22, ease: APPLE_EASE }}
                    >
                      <div className="cf-terminal">
                        <div className="cf-terminal-bar">
                          <span>
                            {sampleValidation?.sandbox_label ?? "Execution Sandbox · Isolated Temp Workspace"}
                          </span>
                          <span style={{ color: "#1B6E39", fontWeight: 600 }}>
                            {sampleValidation?.overall_status ?? "PENDING"}
                          </span>
                        </div>
                        <div className="cf-terminal-body">
                          {sampleValidation?.raw_output
                            ? sampleValidation.raw_output
                            : "Run isolated validation in the Workspace to inspect real Pytest execution output here."}
                        </div>
                      </div>
                    </motion.div>
                  )}
                </AnimatePresence>
              </div>
            </div>
          </SectionReveal>
        </div>
      </section>

      {/* Story Section 4: Measure what matters */}
      <section id="benchmarks" className="cf-section cf-section-alt">
        <div className="cf-container">
          <SectionReveal style={{ maxWidth: 680 }}>
            <div className="cf-eyebrow">04 · Benchmarks &amp; Quality</div>
            <h2 className="cf-story-heading">Measure what matters.</h2>
            <p className="cf-story-copy">
              A high test pass rate alone never guarantees a strong challenge. CodeForge scores every
              task across six dimensions and runs repeatability and similarity benchmarks across seeds.
            </p>
          </SectionReveal>

          <div
            style={{
              display: "grid",
              gridTemplateColumns: "repeat(auto-fit, minmax(220px, 1fr))",
              gap: 16,
              marginTop: 44,
            }}
          >
            {[
              {
                label: "Challenge Diversity",
                value: diversityPct,
                desc: "Pairwise dissimilarity across generated tasks",
              },
              {
                label: "Unique Challenges",
                value: uniquenessLabel,
                desc: "Zero near-duplicate specifications detected",
              },
              {
                label: "Seed Repeatability",
                value: repeatabilityPct,
                desc: "Deterministic reproduction under fixed seed",
              },
              {
                label: "Quality Score",
                value: `${qualityScore} / 100`,
                desc: "Weighted across completeness, realism & coverage",
              },
            ].map((item, idx) => (
              <SectionReveal key={item.label} delay={idx * 0.06}>
                <div className="cf-surface" style={{ padding: "24px 24px" }}>
                  <div style={{ fontSize: 13, fontWeight: 500, color: "#6E6E73" }}>{item.label}</div>
                  <div
                    style={{
                      fontSize: 36,
                      fontWeight: 600,
                      letterSpacing: "-0.03em",
                      color: "#1D1D1F",
                      marginTop: 8,
                    }}
                  >
                    {item.value}
                  </div>
                  <div style={{ fontSize: 13, color: "#86868B", marginTop: 8, lineHeight: 1.45 }}>
                    {item.desc}
                  </div>
                </div>
              </SectionReveal>
            ))}
          </div>

          <SectionReveal style={{ marginTop: 48, textAlign: "center" }}>
            <button
              type="button"
              className="cf-btn-primary"
              onClick={() => onLaunch("benchmarks")}
            >
              Inspect Benchmark Suite
              <ArrowRight size={16} />
            </button>
          </SectionReveal>
        </div>
      </section>

      {/* Quiet Footer */}
      <footer
        style={{
          background: "#FFFFFF",
          borderTop: "1px solid #E8E8ED",
          padding: "36px 0",
        }}
      >
        <div
          className="cf-container"
          style={{
            display: "flex",
            alignItems: "center",
            justifyContent: "space-between",
            flexWrap: "wrap",
            gap: 16,
            fontSize: 13,
            color: "#6E6E73",
          }}
        >
          <div style={{ display: "flex", alignItems: "center", gap: 8 }}>
            <CodeForgeMark size={16} />
            <span style={{ fontWeight: 600, color: "#1D1D1F" }}>CodeForge</span>
            <span>· Turn Existing Codebases Into Validated Coding Challenges.</span>
          </div>
          <div style={{ display: "flex", gap: 20 }}>
            <button
              type="button"
              className="cf-link-btn"
              style={{ fontSize: 13 }}
              onClick={() => onLaunch("overview")}
            >
              Open Workspace
            </button>
            <button
              type="button"
              className="cf-link-btn"
              style={{ fontSize: 13 }}
              onClick={() => onLaunch("studio")}
            >
              Challenge Studio
            </button>
          </div>
        </div>
      </footer>
    </div>
  );
}
