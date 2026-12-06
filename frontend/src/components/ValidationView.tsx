import React, { useState } from "react";
import { motion } from "motion/react";
import { ArrowRight, Play, ShieldCheck, Terminal } from "lucide-react";
import { api } from "../api";
import type {
  Challenge,
  GeneratedTestSuite,
  QualityReport,
  ReferenceSolution,
  RepositoryAnalysis,
  RuntimeHealth,
  ValidationReport,
} from "../types";
import { StatusPill } from "./Common";

const APPLE_EASE: [number, number, number, number] = [0.22, 1, 0.36, 1];

interface ValidationViewProps {
  analysis: RepositoryAnalysis | null;
  runtime: RuntimeHealth | null;
  challenges: Challenge[];
  selectedChallengeId: string | null;
  solutionMap: Record<string, ReferenceSolution>;
  testSuiteMap: Record<string, GeneratedTestSuite>;
  validationMap: Record<string, ValidationReport>;
  qualityMap: Record<string, QualityReport>;
  onSelectChallenge: (id: string) => void;
  onTestsGenerated: (challengeId: string, suite: GeneratedTestSuite, qual: QualityReport) => void;
  onValidated: (challengeId: string, report: ValidationReport, qual: QualityReport) => void;
  onGoToStudio: () => void;
}

export function ValidationView({
  analysis,
  runtime,
  challenges,
  selectedChallengeId,
  solutionMap,
  testSuiteMap,
  validationMap,
  qualityMap,
  onSelectChallenge,
  onTestsGenerated,
  onValidated,
  onGoToStudio,
}: ValidationViewProps) {
  const [mode, setMode] = useState<"auto" | "fallback" | "llm">("auto");
  const [loadingStep, setLoadingStep] = useState<"tests" | "validate" | null>(null);
  const [error, setError] = useState<string | null>(null);

  if (!analysis || challenges.length === 0) {
    return (
      <div>
        <h1 className="cf-page-title">Validation</h1>
        <p className="cf-page-sub">
          Generate a challenge and reference solution first to create tests and run validation.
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
  const suite = testSuiteMap[challenge.id] ?? null;
  const report = validationMap[challenge.id] ?? null;
  const quality = qualityMap[challenge.id] ?? null;

  const handleGenerateTests = async () => {
    setError(null);
    setLoadingStep("tests");
    try {
      const res = await api.generateTests(challenge.id, mode);
      onTestsGenerated(challenge.id, res.test_suite, res.quality);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to generate automated tests.");
    } finally {
      setLoadingStep(null);
    }
  };

  const handleValidate = async () => {
    setError(null);
    setLoadingStep("validate");
    try {
      const res = await api.validateChallenge(challenge.id);
      onValidated(challenge.id, res.validation, res.quality);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Validation execution failed.");
    } finally {
      setLoadingStep(null);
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
          <h1 className="cf-page-title">Validation</h1>
          <p className="cf-page-sub">
            Independent Pytest generation and isolated verification against a temporary working
            copy.
          </p>
        </div>
        <StatusPill
          label={runtime?.sandbox_label ?? "Non-Sandboxed Local Subprocess"}
          tone={runtime?.docker_available ? "success" : "warning"}
        />
      </div>

      {/* Control Strip */}
      <div
        className="cf-surface-muted"
        style={{
          padding: "18px 20px",
          marginTop: 24,
          display: "grid",
          gridTemplateColumns: "minmax(240px, 1fr) 170px auto auto",
          gap: 12,
          alignItems: "end",
        }}
      >
        <div>
          <label style={{ display: "block", fontSize: 12, color: "#6E6E73", marginBottom: 6 }}>
            Challenge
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
            Test Mode
          </label>
          <select
            className="cf-input"
            value={mode}
            onChange={(e) => setMode(e.target.value as "auto" | "fallback" | "llm")}
          >
            <option value="auto">Auto</option>
            <option value="fallback">Fallback</option>
            <option value="llm">OpenAI LLM</option>
          </select>
        </div>

        <button
          type="button"
          className="cf-btn-secondary"
          style={{ height: 40 }}
          disabled={loadingStep !== null}
          onClick={handleGenerateTests}
        >
          <ShieldCheck size={15} />
          {loadingStep === "tests" ? "Generating…" : "1. Generate Tests"}
        </button>

        <button
          type="button"
          className="cf-btn-primary"
          style={{ height: 40 }}
          disabled={loadingStep !== null || !solution || !suite}
          onClick={handleValidate}
        >
          <Play size={14} />
          {loadingStep === "validate" ? "Running Pytest…" : "2. Run Validation"}
        </button>
      </div>

      {!solution && (
        <div
          style={{
            marginTop: 14,
            padding: "11px 15px",
            borderRadius: 10,
            background: "#FFF8EB",
            border: "1px solid #F0D7A8",
            color: "#8C5A00",
            fontSize: 13,
          }}
        >
          Generate a reference solution on the <strong>Solutions</strong> tab before running
          validation.
        </div>
      )}

      {error && (
        <div
          style={{
            marginTop: 14,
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

      {/* Quiet Technical Validation Terminal & Metrics */}
      {report && (
        <motion.div
          initial={{ opacity: 0, y: 10 }}
          animate={{ opacity: 1, y: 0 }}
          transition={{ duration: 0.3, ease: APPLE_EASE }}
          style={{ marginTop: 28 }}
        >
          <div
            style={{
              display: "grid",
              gridTemplateColumns: "repeat(auto-fit, minmax(170px, 1fr))",
              gap: 12,
            }}
          >
            {[
              {
                label: "Validation Status",
                value: report.overall_status,
                sub: `Execution: ${report.execution_status}`,
              },
              {
                label: "Generated Tests",
                value: `${report.passed_tests} / ${report.total_tests}`,
                sub: `${report.failed_tests} failed · ${report.pass_rate}% pass`,
              },
              {
                label: "Existing Repo Tests",
                value:
                  report.existing_tests_total > 0
                    ? `${report.existing_tests_passed} / ${report.existing_tests_total}`
                    : "None",
                sub: `Regression check: ${report.existing_tests_status}`,
              },
              {
                label: "Execution Duration",
                value: `${report.duration_seconds.toFixed(2)}s`,
                sub:
                  report.execution_mode === "docker_sandbox"
                    ? "Docker isolated container"
                    : "Non-sandboxed subprocess",
              },
            ].map((item) => (
              <div key={item.label} className="cf-surface-muted" style={{ padding: "15px 17px" }}>
                <div style={{ fontSize: 12, color: "#6E6E73" }}>{item.label}</div>
                <div style={{ fontSize: 23, fontWeight: 600, marginTop: 4 }}>{item.value}</div>
                <div style={{ fontSize: 12, color: "#86868B", marginTop: 3 }}>{item.sub}</div>
              </div>
            ))}
          </div>

          <div className="cf-terminal" style={{ marginTop: 20 }}>
            <div className="cf-terminal-bar">
              <span style={{ display: "inline-flex", alignItems: "center", gap: 7 }}>
                <Terminal size={13} />
                {report.sandbox_label}
              </span>
              <StatusPill
                label={report.overall_status}
                tone={
                  report.overall_status === "VALIDATED"
                    ? "success"
                    : report.overall_status === "PARTIAL"
                    ? "warning"
                    : "error"
                }
              />
            </div>
            <div className="cf-terminal-body">
              {report.raw_output || "(no stdout captured)"}
              {report.existing_tests_output
                ? `\n\n--- Existing Repository Regression Suite ---\n${report.existing_tests_output}`
                : ""}
            </div>
          </div>

          {report.test_cases.length > 0 && (
            <div className="cf-surface" style={{ marginTop: 20, overflow: "hidden" }}>
              <table className="cf-table">
                <thead>
                  <tr>
                    <th>Test Case</th>
                    <th>Status</th>
                    <th>Duration</th>
                  </tr>
                </thead>
                <tbody>
                  {report.test_cases.map((tc) => (
                    <tr key={`${tc.classname}.${tc.name}`}>
                      <td className="mono" style={{ fontSize: 12.5 }}>
                        {tc.name}
                      </td>
                      <td>
                        <StatusPill
                          label={tc.status.toUpperCase()}
                          tone={tc.status === "passed" ? "success" : "error"}
                        />
                      </td>
                      <td style={{ color: "#6E6E73" }}>{tc.duration_seconds.toFixed(4)}s</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </motion.div>
      )}

      {/* Generated Test Code */}
      {suite && (
        <div style={{ marginTop: 28 }}>
          <div
            style={{
              display: "flex",
              justifyContent: "space-between",
              alignItems: "center",
              marginBottom: 12,
              flexWrap: "wrap",
              gap: 10,
            }}
          >
            <div>
              <h3 style={{ fontSize: 16, fontWeight: 600, margin: 0 }}>Automated Pytest Suite</h3>
              <span className="mono" style={{ fontSize: 12, color: "#6E6E73" }}>
                {suite.test_file_path} · {suite.test_count} test functions
              </span>
            </div>
            <div style={{ display: "flex", gap: 6, flexWrap: "wrap" }}>
              {suite.categories_covered.map((cat) => (
                <StatusPill key={cat} label={cat.replace("_", " ")} tone="accent" />
              ))}
            </div>
          </div>
          <pre className="cf-code-block">{suite.test_code}</pre>
        </div>
      )}

      {/* 6-Dimension Challenge Quality Breakdown */}
      {quality && (
        <div style={{ marginTop: 32 }}>
          <hr className="cf-divider" />
          <div
            style={{
              display: "flex",
              justifyContent: "space-between",
              alignItems: "flex-end",
              flexWrap: "wrap",
              gap: 12,
            }}
          >
            <div>
              <h3 style={{ fontSize: 18, fontWeight: 600, margin: 0 }}>
                Challenge Quality Evaluation
              </h3>
              <p style={{ fontSize: 13, color: "#6E6E73", margin: "6px 0 0", maxWidth: 680 }}>
                {quality.evaluation_principle}
              </p>
            </div>
            <div style={{ textAlign: "right" }}>
              <span style={{ fontSize: 32, fontWeight: 600, letterSpacing: "-0.025em" }}>
                {quality.total_score}
              </span>
              <span style={{ fontSize: 15, color: "#6E6E73" }}> / 100 · Grade {quality.grade}</span>
            </div>
          </div>

          <div
            className="cf-surface"
            style={{
              padding: 22,
              marginTop: 18,
              display: "grid",
              gridTemplateColumns: "repeat(auto-fit, minmax(260px, 1fr))",
              gap: 18,
            }}
          >
            {Object.entries(quality.breakdown).map(([dim, info], idx) => {
              const ratio = info.max > 0 ? Math.min(1, info.score / info.max) : 0;
              return (
                <div key={dim}>
                  <div
                    style={{
                      display: "flex",
                      justifyContent: "space-between",
                      fontSize: 13,
                      marginBottom: 7,
                    }}
                  >
                    <span style={{ fontWeight: 500, textTransform: "capitalize" }}>
                      {dim.replace(/_/g, " ")}
                    </span>
                    <span style={{ color: "#6E6E73" }}>
                      {info.score} / {info.max}
                    </span>
                  </div>
                  <div
                    style={{
                      height: 6,
                      borderRadius: 999,
                      background: "#E8E8ED",
                      overflow: "hidden",
                    }}
                  >
                    <motion.div
                      initial={{ scaleX: 0 }}
                      animate={{ scaleX: ratio }}
                      transition={{ duration: 0.45, delay: idx * 0.05, ease: APPLE_EASE }}
                      style={{
                        height: "100%",
                        width: "100%",
                        transformOrigin: "left center",
                        background: "#0071E3",
                        borderRadius: 999,
                      }}
                    />
                  </div>
                </div>
              );
            })}
          </div>
        </div>
      )}
    </div>
  );
}
