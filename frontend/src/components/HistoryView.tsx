import React, { useEffect, useState } from "react";
import { ArrowUpRight, Search } from "lucide-react";
import { api } from "../api";
import type { Challenge, QualityReport, ValidationReport } from "../types";
import { DifficultyPill, RichInlineText, StatusPill } from "./Common";

interface HistoryViewProps {
  onLoadChallengeBundle: (challengeId: string) => Promise<void>;
}

interface HistoryRow {
  repo_name: string;
  challenge: Challenge;
  quality: QualityReport | null;
  validation: ValidationReport | null;
  has_solution: boolean;
  has_tests: boolean;
}

export function HistoryView({ onLoadChallengeBundle }: HistoryViewProps) {
  const [items, setItems] = useState<HistoryRow[]>([]);
  const [query, setQuery] = useState("");
  const [page, setPage] = useState(1);
  const [total, setTotal] = useState(0);
  const pageSize = 25;
  const [loading, setLoading] = useState(true);
  const [openingId, setOpeningId] = useState<string | null>(null);

  useEffect(() => {
    setLoading(true);
    api
      .listChallenges(undefined, page, pageSize)
      .then((res) => {
        setItems(res.items);
        setTotal(res.total);
      })
      .catch(() => {})
      .finally(() => setLoading(false));
  }, [page]);

  const filtered = items.filter((row) => {
    const q = query.trim().toLowerCase();
    if (!q) return true;
    return (
      row.challenge.title.toLowerCase().includes(q) ||
      row.repo_name.toLowerCase().includes(q) ||
      row.challenge.target_module.toLowerCase().includes(q)
    );
  });

  const handleOpen = async (id: string) => {
    setOpeningId(id);
    try {
      await onLoadChallengeBundle(id);
    } finally {
      setOpeningId(null);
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
          <h1 className="cf-page-title">History</h1>
          <p className="cf-page-sub">
            Browse all challenges, implementations, tests, and validation records saved in SQLite.
          </p>
        </div>
        <div style={{ position: "relative", minWidth: 260 }}>
          <Search
            size={15}
            color="#86868B"
            style={{ position: "absolute", left: 12, top: 12, pointerEvents: "none" }}
          />
          <input
            type="text"
            className="cf-input"
            placeholder="Filter by title, repo, or module…"
            style={{ paddingLeft: 34 }}
            value={query}
            onChange={(e) => setQuery(e.target.value)}
          />
        </div>
      </div>

      {loading ? (
        <div className="cf-surface-muted" style={{ padding: 24, marginTop: 28, color: "#6E6E73", fontSize: 14 }}>
          Loading challenge history…
        </div>
      ) : filtered.length === 0 ? (
        <div className="cf-surface-muted" style={{ padding: 24, marginTop: 28, color: "#6E6E73", fontSize: 14 }}>
          No matching challenges found in database.
        </div>
      ) : (
        <div className="cf-surface" style={{ marginTop: 24, overflowX: "auto" }}>
          <table className="cf-table">
            <thead>
              <tr>
                <th>Challenge</th>
                <th>Repository</th>
                <th>Difficulty</th>
                <th>Mode</th>
                <th>Quality</th>
                <th>Validation</th>
                <th />
              </tr>
            </thead>
            <tbody>
              {filtered.map((row) => {
                const { challenge, quality, validation } = row;
                const valTone = !validation
                  ? "neutral"
                  : validation.overall_status === "VALIDATED"
                  ? "success"
                  : validation.overall_status === "PARTIAL"
                  ? "warning"
                  : "error";
                return (
                  <tr key={challenge.id}>
                    <td>
                      <div style={{ fontWeight: 500 }}>
                        <RichInlineText text={challenge.title} />
                      </div>
                      <div className="mono" style={{ fontSize: 11.5, color: "#86868B", marginTop: 2 }}>
                        {challenge.target_module}
                      </div>
                    </td>
                    <td style={{ color: "#6E6E73", whiteSpace: "nowrap" }}>{row.repo_name}</td>
                    <td>
                      <DifficultyPill level={challenge.difficulty_level} />
                    </td>
                    <td>
                      <StatusPill
                        label={challenge.generation_mode === "llm" ? "LLM" : "Fallback"}
                        tone={challenge.generation_mode === "llm" ? "accent" : "warning"}
                      />
                    </td>
                    <td style={{ fontWeight: 500, whiteSpace: "nowrap" }}>
                      {quality ? `${quality.total_score}/100` : "—"}
                    </td>
                    <td style={{ whiteSpace: "nowrap" }}>
                      <StatusPill
                        label={
                          validation
                            ? `${validation.overall_status} (${validation.passed_tests}/${validation.total_tests})`
                            : "Not Run"
                        }
                        tone={valTone}
                      />
                    </td>
                    <td style={{ textAlign: "right" }}>
                      <button
                        type="button"
                        className="cf-btn-secondary"
                        style={{ padding: "6px 12px", fontSize: 12.5 }}
                        disabled={openingId === challenge.id}
                        onClick={() => handleOpen(challenge.id)}
                      >
                        {openingId === challenge.id ? "Loading…" : "Open"}
                        <ArrowUpRight size={13} />
                      </button>
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
          {total > pageSize && (
            <div
              style={{
                display: "flex",
                justifyContent: "space-between",
                alignItems: "center",
                padding: "12px 16px",
                borderTop: "1px solid #E8E8ED",
                fontSize: 13,
                color: "#6E6E73",
              }}
            >
              <span>
                Page {page} of {Math.max(1, Math.ceil(total / pageSize))} ({total} total)
              </span>
              <div style={{ display: "flex", gap: 8 }}>
                <button
                  type="button"
                  className="cf-btn-secondary"
                  style={{ padding: "5px 12px", fontSize: 12.5 }}
                  disabled={page <= 1}
                  onClick={() => setPage((p) => Math.max(1, p - 1))}
                >
                  Previous
                </button>
                <button
                  type="button"
                  className="cf-btn-secondary"
                  style={{ padding: "5px 12px", fontSize: 12.5 }}
                  disabled={page * pageSize >= total}
                  onClick={() => setPage((p) => p + 1)}
                >
                  Next
                </button>
              </div>
            </div>
          )}
        </div>
      )}
    </div>
  );
}
