import React, { useState } from "react";
import { AnimatePresence, motion } from "motion/react";
import { ArrowRight, Code2, ShieldCheck, Sparkles } from "lucide-react";
import { api } from "../api";
import type { Challenge, QualityReport, RepositoryAnalysis, RuntimeHealth } from "../types";
import { DifficultyPill, RichInlineText, StatusPill } from "./Common";

const APPLE_EASE: [number, number, number, number] = [0.22, 1, 0.36, 1];

interface StudioViewProps {
  analysis: RepositoryAnalysis | null;
  runtime: RuntimeHealth | null;
  challenges: Challenge[];
  selectedChallengeId: string | null;
  qualityMap: Record<string, QualityReport>;
  onChallengesGenerated: (items: { challenge: Challenge; quality: QualityReport }[]) => void;
  onSelectChallenge: (id: string) => void;
  onGoToRepositories: () => void;
  onGoToSolutions: () => void;
  onGoToValidation: () => void;
}

export function StudioView({
  analysis,
  runtime,
  challenges,
  selectedChallengeId,
  qualityMap,
  onChallengesGenerated,
  onSelectChallenge,
  onGoToRepositories,
  onGoToSolutions,
  onGoToValidation,
}: StudioViewProps) {
  const [count, setCount] = useState(3);
  const [seed, setSeed] = useState(42);
  const [mode, setMode] = useState<"auto" | "fallback" | "llm">("auto");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  if (!analysis) {
    return (
      <div>
        <h1 className="cf-page-title">Challenge Studio</h1>
        <p className="cf-page-sub">
          Analyze a codebase first to synthesize tailored engineering challenges.
        </p>
        <div className="cf-surface-muted" style={{ padding: 28, marginTop: 28 }}>
          <div style={{ fontSize: 15, fontWeight: 500 }}>No repository is currently loaded.</div>
          <p style={{ fontSize: 14, color: "#6E6E73", margin: "8px 0 18px" }}>
            Upload a ZIP archive, clone a public GitHub repo, or load the bundled sample repository.
          </p>
          <button type="button" className="cf-btn-primary cf-btn-sm" onClick={onGoToRepositories}>
            Go to Repositories
            <ArrowRight size={14} />
          </button>
        </div>
      </div>
    );
  }

  const handleGenerate = async () => {
    setError(null);
    setLoading(true);
    try {
      const res = await api.generateChallenges(analysis.repo_id, count, seed, mode);
      onChallengesGenerated(res.challenges);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to generate challenges.");
    } finally {
      setLoading(false);
    }
  };

  const activeChallenge =
    challenges.find((c) => c.id === selectedChallengeId) ?? challenges[0] ?? null;
  const activeQuality = activeChallenge ? qualityMap[activeChallenge.id] : undefined;

  return (
    <div>
      <div
        style={{
          display: "flex",
          justifyContent: "space-between",
          alignItems: "flex-end",
          gap: 16,
          flexWrap: "wrap",
        }}
      >
        <div>
          <h1 className="cf-page-title">Challenge Studio</h1>
          <p className="cf-page-sub">
            Synthesize realistic, repository-grounded engineering tasks for{" "}
            <span className="mono" style={{ color: "#1D1D1F" }}>
              {analysis.repo_name}
            </span>
            .
          </p>
        </div>
        <StatusPill
          label={
            runtime?.openai_configured
              ? `OpenAI Ready (${runtime.openai_model})`
              : "Deterministic AST Fallback Active"
          }
          tone={runtime?.openai_configured ? "accent" : "warning"}
        />
      </div>

      {/* Controls */}
      <div
        className="cf-surface-muted"
        style={{
          padding: "18px 20px",
          marginTop: 24,
          display: "grid",
          gridTemplateColumns: "repeat(auto-fit, minmax(160px, 1fr))",
          gap: 14,
          alignItems: "end",
        }}
      >
        <div>
          <label style={{ display: "block", fontSize: 12, color: "#6E6E73", marginBottom: 6 }}>
            Challenge Count
          </label>
          <input
            type="number"
            min={1}
            max={6}
            className="cf-input"
            value={count}
            onChange={(e) => setCount(Math.max(1, Math.min(6, Number(e.target.value) || 3)))}
          />
        </div>
        <div>
          <label style={{ display: "block", fontSize: 12, color: "#6E6E73", marginBottom: 6 }}>
            Deterministic Seed
          </label>
          <input
            type="number"
            min={0}
            max={999999}
            className="cf-input"
            value={seed}
            onChange={(e) => setSeed(Number(e.target.value) || 0)}
          />
        </div>
        <div>
          <label style={{ display: "block", fontSize: 12, color: "#6E6E73", marginBottom: 6 }}>
            Generation Mode
          </label>
          <select
            className="cf-input"
            value={mode}
            onChange={(e) => setMode(e.target.value as "auto" | "fallback" | "llm")}
          >
            <option value="auto">Auto (OpenAI if configured)</option>
            <option value="fallback">Deterministic Fallback</option>
            <option value="llm">Require OpenAI LLM</option>
          </select>
        </div>
        <button
          type="button"
          className="cf-btn-primary"
          style={{ height: 40 }}
          disabled={loading}
          onClick={handleGenerate}
        >
          <Sparkles size={15} />
          {loading ? "Generating…" : "Generate Challenges"}
        </button>
      </div>

      {error && (
        <div
          style={{
            marginTop: 16,
            padding: "12px 16px",
            borderRadius: 12,
            background: "#FEF0EF",
            border: "1px solid #F4C7C4",
            color: "#B82B25",
            fontSize: 13.5,
          }}
        >
          {error}
        </div>
      )}

      {/* Challenge Selector + Detail View */}
      {challenges.length > 0 && (
        <div
          style={{
            display: "grid",
            gridTemplateColumns: "minmax(250px, 310px) minmax(0, 1fr)",
            gap: 24,
            marginTop: 28,
            alignItems: "start",
          }}
        >
          {/* Left Rail List */}
          <div style={{ display: "flex", flexDirection: "column", gap: 10 }}>
            {challenges.map((ch, idx) => {
              const selected = activeChallenge?.id === ch.id;
              return (
                <button
                  key={ch.id}
                  type="button"
                  onClick={() => onSelectChallenge(ch.id)}
                  style={{
                    textAlign: "left",
                    padding: "15px 16px",
                    borderRadius: 14,
                    border: selected ? "1px solid #0071E3" : "1px solid #E8E8ED",
                    background: selected ? "#FFFFFF" : "#F5F5F7",
                    boxShadow: selected ? "0 2px 10px rgba(0, 113, 227, 0.08)" : "none",
                    cursor: "pointer",
                    transition: "border-color 0.18s ease, background-color 0.18s ease",
                  }}
                >
                  <div
                    style={{
                      display: "flex",
                      justifyContent: "space-between",
                      alignItems: "center",
                      marginBottom: 8,
                    }}
                  >
                    <span style={{ fontSize: 11.5, fontWeight: 600, color: "#86868B" }}>
                      Challenge {idx + 1}
                    </span>
                    <DifficultyPill level={ch.difficulty_level} />
                  </div>
                  <div style={{ fontSize: 14, fontWeight: 600, color: "#1D1D1F", lineHeight: 1.35 }}>
                    <RichInlineText text={ch.title} />
                  </div>
                  <div className="mono" style={{ fontSize: 11.5, color: "#6E6E73", marginTop: 6 }}>
                    {ch.target_module}
                  </div>
                </button>
              );
            })}
          </div>

          {/* Right Detail Panel */}
          <AnimatePresence mode="wait">
            {activeChallenge && (
              <motion.div
                key={activeChallenge.id}
                initial={{ opacity: 0, y: 8 }}
                animate={{ opacity: 1, y: 0 }}
                exit={{ opacity: 0, y: -6 }}
                transition={{ duration: 0.24, ease: APPLE_EASE }}
                className="cf-surface"
                style={{ padding: 30 }}
              >
                <div
                  style={{
                    display: "flex",
                    justifyContent: "space-between",
                    alignItems: "center",
                    flexWrap: "wrap",
                    gap: 10,
                  }}
                >
                  <div style={{ display: "flex", gap: 8, flexWrap: "wrap" }}>
                    <DifficultyPill level={activeChallenge.difficulty_level} />
                    <StatusPill
                      label={
                        activeChallenge.generation_mode === "llm"
                          ? "OpenAI LLM"
                          : "Deterministic Fallback"
                      }
                      tone={activeChallenge.generation_mode === "llm" ? "accent" : "warning"}
                    />
                    <StatusPill label={activeChallenge.estimated_completion_time} />
                    {activeQuality && (
                      <StatusPill
                        label={`Quality ${activeQuality.total_score}/100`}
                        tone="success"
                      />
                    )}
                    {activeChallenge.spec_metadata?.verification && (
                      <StatusPill
                        label={
                          activeChallenge.spec_metadata.verification.accepted
                            ? "Gates Verified"
                            : "Gate Warnings"
                        }
                        tone={activeChallenge.spec_metadata.verification.accepted ? "success" : "warning"}
                      />
                    )}
                  </div>

                  <div style={{ display: "flex", gap: 8 }}>
                    <button
                      type="button"
                      className="cf-btn-secondary"
                      style={{ padding: "7px 14px", fontSize: 13 }}
                      onClick={onGoToSolutions}
                    >
                      <Code2 size={14} />
                      Solution
                    </button>
                    <button
                      type="button"
                      className="cf-btn-primary cf-btn-sm"
                      onClick={onGoToValidation}
                    >
                      <ShieldCheck size={14} />
                      Tests &amp; Validation
                    </button>
                  </div>
                </div>

                <h2
                  style={{
                    fontSize: 24,
                    fontWeight: 600,
                    letterSpacing: "-0.02em",
                    margin: "18px 0 12px",
                  }}
                >
                  <RichInlineText text={activeChallenge.title} />
                </h2>

                <p style={{ fontSize: 15, color: "#1D1D1F", lineHeight: 1.65, margin: 0 }}>
                  <RichInlineText text={activeChallenge.problem_description} />
                </p>

                <div
                  className="cf-surface-muted"
                  style={{ padding: "14px 18px", marginTop: 20 }}
                >
                  <div style={{ fontSize: 11.5, fontWeight: 600, color: "#86868B", textTransform: "uppercase" }}>
                    Business Context
                  </div>
                  <div style={{ fontSize: 14, color: "#1D1D1F", marginTop: 5, lineHeight: 1.55 }}>
                    <RichInlineText text={activeChallenge.business_context} />
                  </div>
                </div>

                <hr className="cf-divider" style={{ margin: "24px 0" }} />

                <div
                  style={{
                    display: "grid",
                    gridTemplateColumns: "repeat(auto-fit, minmax(240px, 1fr))",
                    gap: 24,
                  }}
                >
                  <div>
                    <h4 style={{ fontSize: 13, fontWeight: 600, margin: "0 0 10px" }}>
                      Technical Requirements
                    </h4>
                    <ul style={{ margin: 0, paddingLeft: 18, fontSize: 13.5, lineHeight: 1.65, color: "#1D1D1F" }}>
                      {activeChallenge.technical_requirements.map((req, i) => (
                        <li key={i} style={{ marginBottom: 6 }}>
                          <RichInlineText text={req} />
                        </li>
                      ))}
                    </ul>
                  </div>

                  <div>
                    <h4 style={{ fontSize: 13, fontWeight: 600, margin: "0 0 10px" }}>
                      Acceptance Criteria
                    </h4>
                    <ul style={{ margin: 0, paddingLeft: 18, fontSize: 13.5, lineHeight: 1.65, color: "#1D1D1F" }}>
                      {activeChallenge.acceptance_criteria.map((ac, i) => (
                        <li key={i} style={{ marginBottom: 6 }}>
                          <RichInlineText text={ac} />
                        </li>
                      ))}
                    </ul>
                  </div>
                </div>

                <hr className="cf-divider" style={{ margin: "24px 0" }} />

                <div
                  style={{
                    display: "grid",
                    gridTemplateColumns: "repeat(auto-fit, minmax(240px, 1fr))",
                    gap: 24,
                  }}
                >
                  <div>
                    <h4 style={{ fontSize: 13, fontWeight: 600, margin: "0 0 10px" }}>
                      Edge Cases
                    </h4>
                    <ul style={{ margin: 0, paddingLeft: 18, fontSize: 13.5, lineHeight: 1.65, color: "#6E6E73" }}>
                      {activeChallenge.edge_cases.map((ec, i) => (
                        <li key={i} style={{ marginBottom: 5 }}>
                          <RichInlineText text={ec} />
                        </li>
                      ))}
                    </ul>
                  </div>

                  <div>
                    <h4 style={{ fontSize: 13, fontWeight: 600, margin: "0 0 10px" }}>
                      Expected Behavior &amp; Files
                    </h4>
                    <p style={{ fontSize: 13.5, color: "#6E6E73", lineHeight: 1.6, margin: "0 0 12px" }}>
                      <RichInlineText text={activeChallenge.expected_behavior} />
                    </p>
                    <div style={{ display: "flex", gap: 6, flexWrap: "wrap" }}>
                      {activeChallenge.relevant_files.map((rf) => (
                        <span key={rf} className="cf-pill mono" style={{ fontSize: 11.5 }}>
                          {rf}
                        </span>
                      ))}
                    </div>
                  </div>
                </div>
              </motion.div>
            )}
          </AnimatePresence>
        </div>
      )}
    </div>
  );
}
