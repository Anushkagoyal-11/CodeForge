import React, { useState } from "react";
import { AnimatePresence, motion } from "motion/react";
import { ArrowRight, Code2 } from "lucide-react";
import { api } from "../api";
import type { Challenge, QualityReport, ReferenceSolution, RepositoryAnalysis } from "../types";
import { DifficultyPill, RichInlineText, StatusPill } from "./Common";

const APPLE_EASE: [number, number, number, number] = [0.22, 1, 0.36, 1];

interface SolutionsViewProps {
  analysis: RepositoryAnalysis | null;
  challenges: Challenge[];
  selectedChallengeId: string | null;
  solutionMap: Record<string, ReferenceSolution>;
  onSelectChallenge: (id: string) => void;
  onSolutionGenerated: (challengeId: string, sol: ReferenceSolution, qual: QualityReport) => void;
  onGoToStudio: () => void;
  onGoToValidation: () => void;
}

export function SolutionsView({
  analysis,
  challenges,
  selectedChallengeId,
  solutionMap,
  onSelectChallenge,
  onSolutionGenerated,
  onGoToStudio,
  onGoToValidation,
}: SolutionsViewProps) {
  const [mode, setMode] = useState<"auto" | "fallback" | "llm">("auto");
  const [codeTab, setCodeTab] = useState<"code" | "diff">("code");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  if (!analysis || challenges.length === 0) {
    return (
      <div>
        <h1 className="cf-page-title">Reference Solutions</h1>
        <p className="cf-page-sub">
          Generate challenges in Challenge Studio first to synthesize working implementations.
        </p>
        <div className="cf-surface-muted" style={{ padding: 28, marginTop: 28 }}>
          <button type="button" className="cf-btn-primary cf-btn-sm" onClick={onGoToStudio}>
            Open Challenge Studio
            <ArrowRight size={14} />
          </button>
        </div>
      </div>
    );
  }

  const challenge = challenges.find((c) => c.id === selectedChallengeId) ?? challenges[0];
  const solution = solutionMap[challenge.id] ?? null;

  const handleGenerate = async () => {
    setError(null);
    setLoading(true);
    try {
      const res = await api.generateSolution(challenge.id, mode);
      onSolutionGenerated(challenge.id, res.solution, res.quality);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to generate reference solution.");
    } finally {
      setLoading(false);
    }
  };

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
          <h1 className="cf-page-title">Reference Solutions</h1>
          <p className="cf-page-sub">
            Working implementations synthesized for an isolated copy. Original files remain
            unchanged.
          </p>
        </div>
        {solution && (
          <button type="button" className="cf-btn-primary cf-btn-sm" onClick={onGoToValidation}>
            Continue to Validation
            <ArrowRight size={14} />
          </button>
        )}
      </div>

      {/* Challenge Selector + Mode */}
      <div
        className="cf-surface-muted"
        style={{
          padding: "18px 20px",
          marginTop: 24,
          display: "grid",
          gridTemplateColumns: "minmax(260px, 1fr) 210px auto",
          gap: 12,
          alignItems: "end",
        }}
      >
        <div>
          <label style={{ display: "block", fontSize: 12, color: "#6E6E73", marginBottom: 6 }}>
            Target Challenge
          </label>
          <select
            className="cf-input"
            value={challenge.id}
            onChange={(e) => onSelectChallenge(e.target.value)}
          >
            {challenges.map((c) => (
              <option key={c.id} value={c.id}>
                [{c.difficulty_level}] {c.title.replace(/`/g, "")}
              </option>
            ))}
          </select>
        </div>

        <div>
          <label style={{ display: "block", fontSize: 12, color: "#6E6E73", marginBottom: 6 }}>
            Implementation Mode
          </label>
          <select
            className="cf-input"
            value={mode}
            onChange={(e) => setMode(e.target.value as "auto" | "fallback" | "llm")}
          >
            <option value="auto">Auto</option>
            <option value="fallback">Deterministic Fallback</option>
            <option value="llm">OpenAI LLM</option>
          </select>
        </div>

        <button
          type="button"
          className="cf-btn-primary"
          style={{ height: 40 }}
          disabled={loading}
          onClick={handleGenerate}
        >
          <Code2 size={15} />
          {loading ? "Synthesizing…" : "Generate Reference Solution"}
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

      {solution ? (
        <motion.div
          key={solution.challenge_id + solution.created_at}
          initial={{ opacity: 0, y: 8 }}
          animate={{ opacity: 1, y: 0 }}
          transition={{ duration: 0.25, ease: APPLE_EASE }}
          style={{ marginTop: 28 }}
        >
          <div className="cf-surface" style={{ padding: 26 }}>
            <div style={{ display: "flex", alignItems: "center", gap: 8, flexWrap: "wrap" }}>
              <DifficultyPill level={challenge.difficulty_level} />
              <StatusPill
                label={solution.generation_mode === "llm" ? "OpenAI LLM" : "Deterministic Fallback"}
                tone={solution.generation_mode === "llm" ? "accent" : "warning"}
              />
              <StatusPill label={`${solution.file_changes.length} file change(s)`} />
            </div>
            <h3 style={{ fontSize: 17, fontWeight: 600, margin: "16px 0 8px" }}>
              Implementation Notes
            </h3>
            <p style={{ fontSize: 14.5, color: "#6E6E73", lineHeight: 1.65, margin: 0 }}>
              <RichInlineText text={solution.explanation} />
            </p>
          </div>

          <div
            style={{
              display: "flex",
              alignItems: "center",
              justifyContent: "space-between",
              marginTop: 28,
              marginBottom: 14,
            }}
          >
            <h3 style={{ fontSize: 17, fontWeight: 600, margin: 0 }}>Generated File Changes</h3>
            <div
              style={{
                display: "inline-flex",
                padding: 3,
                borderRadius: 999,
                background: "#F5F5F7",
                border: "1px solid #E8E8ED",
              }}
            >
              {(
                [
                  { id: "code", label: "Full Code" },
                  { id: "diff", label: "Unified Diff" },
                ] as const
              ).map((tab) => {
                const active = codeTab === tab.id;
                return (
                  <button
                    key={tab.id}
                    type="button"
                    onClick={() => setCodeTab(tab.id)}
                    style={{
                      position: "relative",
                      padding: "5px 14px",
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
                        layoutId="solution-code-tab"
                        transition={{ duration: 0.22, ease: APPLE_EASE }}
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
                    <span style={{ position: "relative", zIndex: 1 }}>{tab.label}</span>
                  </button>
                );
              })}
            </div>
          </div>

          <div style={{ display: "grid", gap: 18 }}>
            {solution.file_changes.map((fc) => (
              <div key={fc.path} className="cf-surface" style={{ overflow: "hidden" }}>
                <div
                  style={{
                    display: "flex",
                    alignItems: "center",
                    justifyContent: "space-between",
                    padding: "11px 18px",
                    background: "#F5F5F7",
                    borderBottom: "1px solid #E8E8ED",
                  }}
                >
                  <span className="mono" style={{ fontSize: 12.5, fontWeight: 600 }}>
                    {fc.path}
                  </span>
                  <StatusPill
                    label={fc.action.toUpperCase()}
                    tone={fc.action === "create" ? "success" : "accent"}
                  />
                </div>
                <AnimatePresence mode="wait">
                  <motion.pre
                    key={codeTab}
                    initial={{ opacity: 0 }}
                    animate={{ opacity: 1 }}
                    exit={{ opacity: 0 }}
                    transition={{ duration: 0.16 }}
                    className="cf-code-block"
                    style={{ border: "none", borderRadius: 0, background: "#FFFFFF" }}
                  >
                    {codeTab === "code" ? fc.content : fc.diff || "(new file)"}
                  </motion.pre>
                </AnimatePresence>
              </div>
            ))}
          </div>
        </motion.div>
      ) : (
        <div className="cf-surface-muted" style={{ padding: 28, marginTop: 28, fontSize: 14, color: "#6E6E73" }}>
          Click <strong>Generate Reference Solution</strong> to produce the implementation and diff for{" "}
          <strong><RichInlineText text={challenge.title} /></strong>.
        </div>
      )}
    </div>
  );
}
