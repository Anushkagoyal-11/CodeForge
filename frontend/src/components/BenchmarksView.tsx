import React, { useEffect, useState } from "react";
import { motion } from "motion/react";
import { BarChart3, Download, Play } from "lucide-react";
import { api } from "../api";
import type { BenchmarkReport, RepositoryAnalysis } from "../types";
import { DifficultyPill, RichInlineText, StatusPill } from "./Common";

const APPLE_EASE: [number, number, number, number] = [0.22, 1, 0.36, 1];

interface BenchmarksViewProps {
  analysis: RepositoryAnalysis | null;
  initialBenchmark: BenchmarkReport | null;
  onGoToRepositories: () => void;
}

export function BenchmarksView({
  analysis,
  initialBenchmark,
  onGoToRepositories,
}: BenchmarksViewProps) {
  const [benchmarks, setBenchmarks] = useState<BenchmarkReport[]>(
    initialBenchmark ? [initialBenchmark] : []
  );
  const [selectedId, setSelectedId] = useState<string>(initialBenchmark?.benchmark_id ?? "");
  const [count, setCount] = useState(5);
  const [seed, setSeed] = useState(42);
  const [threshold, setThreshold] = useState(0.65);
  const [mode, setMode] = useState<"auto" | "fallback" | "llm">("auto");
  const [executeValidation, setExecuteValidation] = useState(true);
  const [checkRepeatability, setCheckRepeatability] = useState(true);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    api
      .listBenchmarks()
      .then((res) => {
        if (res.benchmarks.length > 0) {
          setBenchmarks(res.benchmarks);
          setSelectedId((prev) => prev || res.benchmarks[0].benchmark_id);
        }
      })
      .catch(() => {});
  }, []);

  const handleRun = async () => {
    if (!analysis) return;
    setError(null);
    setLoading(true);
    try {
      const res = await api.runBenchmark({
        repo_id: analysis.repo_id,
        count,
        seed,
        mode,
        similarity_threshold: threshold,
        execute_validation: executeValidation,
        check_repeatability: checkRepeatability,
      });
      setBenchmarks((prev) => [res.benchmark, ...prev]);
      setSelectedId(res.benchmark.benchmark_id);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Benchmark run failed.");
    } finally {
      setLoading(false);
    }
  };

  const active =
    benchmarks.find((b) => b.benchmark_id === selectedId) ?? benchmarks[0] ?? null;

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
          <h1 className="cf-page-title">Benchmarks</h1>
          <p className="cf-page-sub">
            Measure challenge diversity, near-duplicate detection, deterministic repeatability, and
            validation pass rates.
          </p>
        </div>
        {active && (
          <div style={{ display: "flex", gap: 8 }}>
            <a
              className="cf-btn-secondary"
              style={{ textDecoration: "none", padding: "7px 14px", fontSize: 13 }}
              href={`/api/benchmarks/${encodeURIComponent(active.benchmark_id)}/download/json`}
            >
              <Download size={14} />
              JSON
            </a>
            <a
              className="cf-btn-secondary"
              style={{ textDecoration: "none", padding: "7px 14px", fontSize: 13 }}
              href={`/api/benchmarks/${encodeURIComponent(active.benchmark_id)}/download/csv`}
            >
              <Download size={14} />
              CSV
            </a>
          </div>
        )}
      </div>

      {/* Experiment Runner */}
      {analysis ? (
        <div className="cf-surface-muted" style={{ padding: "18px 20px", marginTop: 24 }}>
          <div
            style={{
              display: "grid",
              gridTemplateColumns: "repeat(auto-fit, minmax(150px, 1fr))",
              gap: 12,
              alignItems: "end",
            }}
          >
            <div>
              <label style={{ display: "block", fontSize: 12, color: "#6E6E73", marginBottom: 6 }}>
                Challenges
              </label>
              <input
                type="number"
                min={2}
                max={8}
                className="cf-input"
                value={count}
                onChange={(e) => setCount(Math.max(2, Math.min(8, Number(e.target.value) || 5)))}
              />
            </div>
            <div>
              <label style={{ display: "block", fontSize: 12, color: "#6E6E73", marginBottom: 6 }}>
                Fixed Seed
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
                Similarity Cutoff
              </label>
              <input
                type="number"
                step={0.05}
                min={0.35}
                max={0.95}
                className="cf-input"
                value={threshold}
                onChange={(e) => setThreshold(Number(e.target.value) || 0.65)}
              />
            </div>
            <div>
              <label style={{ display: "block", fontSize: 12, color: "#6E6E73", marginBottom: 6 }}>
                Mode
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
              onClick={handleRun}
            >
              <Play size={14} />
              {loading ? "Running…" : "Run Benchmark"}
            </button>
          </div>

          <div style={{ display: "flex", gap: 20, marginTop: 12, fontSize: 13, color: "#6E6E73", flexWrap: "wrap" }}>
            <label style={{ display: "inline-flex", alignItems: "center", gap: 7, cursor: "pointer" }}>
              <input
                type="checkbox"
                checked={executeValidation}
                onChange={(e) => setExecuteValidation(e.target.checked)}
              />
              Execute solutions &amp; Pytest per challenge
            </label>
            <label style={{ display: "inline-flex", alignItems: "center", gap: 7, cursor: "pointer" }}>
              <input
                type="checkbox"
                checked={checkRepeatability}
                onChange={(e) => setCheckRepeatability(e.target.checked)}
              />
              Verify fixed-seed repeatability
            </label>
          </div>
        </div>
      ) : (
        <div className="cf-surface-muted" style={{ padding: 20, marginTop: 24, display: "flex", justifyContent: "space-between", alignItems: "center", gap: 16 }}>
          <span style={{ fontSize: 13.5, color: "#6E6E73" }}>
            Load a repository to launch a new benchmark experiment, or inspect saved reports below.
          </span>
          <button type="button" className="cf-btn-secondary" onClick={onGoToRepositories}>
            Load Repository
          </button>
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

      {benchmarks.length > 1 && (
        <div style={{ marginTop: 20, display: "flex", alignItems: "center", gap: 10 }}>
          <span style={{ fontSize: 13, color: "#6E6E73" }}>Saved Reports:</span>
          <select
            className="cf-input"
            style={{ width: "auto", minWidth: 300, height: 36 }}
            value={active?.benchmark_id ?? ""}
            onChange={(e) => setSelectedId(e.target.value)}
          >
            {benchmarks.map((b) => (
              <option key={b.benchmark_id} value={b.benchmark_id}>
                {b.benchmark_id} · {b.repo_name} (seed={b.seed}, {b.mode})
              </option>
            ))}
          </select>
        </div>
      )}

      {active && (
        <motion.div
          key={active.benchmark_id}
          initial={{ opacity: 0, y: 8 }}
          animate={{ opacity: 1, y: 0 }}
          transition={{ duration: 0.28, ease: APPLE_EASE }}
          style={{ marginTop: 28 }}
        >
          <div
            style={{
              display: "grid",
              gridTemplateColumns: "repeat(auto-fit, minmax(175px, 1fr))",
              gap: 12,
            }}
          >
            {[
              {
                label: "Diversity Score",
                val: `${(active.diversity_score * 100).toFixed(1)}%`,
                sub: `Avg similarity: ${active.avg_pairwise_similarity.toFixed(3)}`,
              },
              {
                label: "Unique Challenges",
                val: `${active.unique_count} / ${active.generated_count}`,
                sub: `${active.duplicate_pairs.length} duplicate pair(s)`,
              },
              {
                label: "Repeatability",
                val: `${(active.repeatability_match_rate * 100).toFixed(0)}%`,
                sub: active.repeatability_verified ? `Seed ${active.seed} verified` : "Variance detected",
              },
              {
                label: "Validation Success",
                val: `${(active.validation_pass_rate * 100).toFixed(0)}%`,
                sub: `Test pass rate: ${(active.test_pass_rate * 100).toFixed(1)}%`,
              },
              {
                label: "Avg Quality",
                val: `${active.avg_quality_score.toFixed(1)}`,
                sub: `File coverage: ${(active.file_coverage_ratio * 100).toFixed(0)}%`,
              },
              {
                label: "Acceptance & Mutation",
                val: `${active.accepted_count ?? active.generated_count} ok / ${active.rejected_count ?? 0} rej`,
                sub:
                  active.mutation_score != null
                    ? `Mutation score: ${(active.mutation_score * 100).toFixed(0)}%`
                    : `Latency: ${active.generation_latency_ms ?? 0}ms`,
              },
            ].map((m) => (
              <div key={m.label} className="cf-surface-muted" style={{ padding: "15px 17px" }}>
                <div style={{ fontSize: 12, color: "#6E6E73" }}>{m.label}</div>
                <div style={{ fontSize: 25, fontWeight: 600, marginTop: 4 }}>{m.val}</div>
                <div style={{ fontSize: 12, color: "#86868B", marginTop: 3 }}>{m.sub}</div>
              </div>
            ))}
          </div>

          {/* Clean Minimal Charts: Quality Bar Chart + Pairwise Similarity Matrix */}
          <div
            style={{
              display: "grid",
              gridTemplateColumns: "repeat(auto-fit, minmax(320px, 1fr))",
              gap: 20,
              marginTop: 24,
            }}
          >
            <div className="cf-surface" style={{ padding: 22 }}>
              <div style={{ display: "flex", alignItems: "center", gap: 8, marginBottom: 16 }}>
                <BarChart3 size={16} color="#0071E3" />
                <span style={{ fontSize: 14, fontWeight: 600 }}>Quality Score by Challenge</span>
              </div>
              <div style={{ display: "grid", gap: 12 }}>
                {active.items.map((item, idx) => (
                  <div key={item.challenge_id}>
                    <div
                      style={{
                        display: "flex",
                        justifyContent: "space-between",
                        fontSize: 12.5,
                        marginBottom: 5,
                      }}
                    >
                      <span className="mono" style={{ color: "#1D1D1F" }}>
                        C{idx + 1} · {item.archetype}
                      </span>
                      <span style={{ fontWeight: 600 }}>{item.quality_score.toFixed(1)} / 100</span>
                    </div>
                    <div style={{ height: 7, borderRadius: 999, background: "#E8E8ED", overflow: "hidden" }}>
                      <motion.div
                        initial={{ scaleX: 0 }}
                        animate={{ scaleX: Math.min(1, item.quality_score / 100) }}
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
                ))}
              </div>
            </div>

            <div className="cf-surface" style={{ padding: 22 }}>
              <div style={{ fontSize: 14, fontWeight: 600, marginBottom: 14 }}>
                Pairwise Similarity Matrix (0 = distinct, 1 = identical)
              </div>
              {active.pairwise_matrix.length > 0 && (
                <div style={{ overflowX: "auto" }}>
                  <table className="cf-table" style={{ textAlign: "center" }}>
                    <thead>
                      <tr>
                        <th style={{ textAlign: "center" }} />
                        {active.pairwise_matrix.map((_, cIdx) => (
                          <th key={cIdx} style={{ textAlign: "center" }}>
                            C{cIdx + 1}
                          </th>
                        ))}
                      </tr>
                    </thead>
                    <tbody>
                      {active.pairwise_matrix.map((row, rIdx) => (
                        <tr key={rIdx}>
                          <td style={{ fontWeight: 600, color: "#6E6E73" }}>C{rIdx + 1}</td>
                          {row.map((val, cIdx) => {
                            const isSelf = rIdx === cIdx;
                            const high = !isSelf && val >= active.similarity_threshold;
                            return (
                              <td
                                key={cIdx}
                                className="mono"
                                style={{
                                  fontSize: 12,
                                  background: isSelf
                                    ? "#F5F5F7"
                                    : high
                                    ? "#FEF0EF"
                                    : `rgba(0, 113, 227, ${Math.min(0.28, val * 0.35).toFixed(2)})`,
                                  color: high ? "#B82B25" : "#1D1D1F",
                                }}
                              >
                                {val.toFixed(2)}
                              </td>
                            );
                          })}
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
            </div>
          </div>

          <div className="cf-surface" style={{ marginTop: 22, overflowX: "auto" }}>
            <table className="cf-table">
              <thead>
                <tr>
                  <th>Challenge</th>
                  <th>Difficulty</th>
                  <th>Target Module</th>
                  <th>Tests</th>
                  <th>Validation</th>
                  <th>Quality</th>
                </tr>
              </thead>
              <tbody>
                {active.items.map((item) => (
                  <tr key={item.challenge_id}>
                    <td style={{ fontWeight: 500 }}>
                      <RichInlineText text={item.title} />
                    </td>
                    <td>
                      <DifficultyPill level={item.difficulty} />
                    </td>
                    <td className="mono" style={{ fontSize: 12 }}>
                      {item.target_module}
                    </td>
                    <td>
                      {item.passed_tests}/{item.total_tests}
                    </td>
                    <td>
                      <StatusPill
                        label={item.validation_status}
                        tone={item.validation_status === "VALIDATED" ? "success" : "warning"}
                      />
                    </td>
                    <td style={{ fontWeight: 600 }}>{item.quality_score.toFixed(1)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </motion.div>
      )}
    </div>
  );
}
