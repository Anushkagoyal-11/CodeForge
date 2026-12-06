import React from "react";
import { ArrowRight } from "lucide-react";
import type {
  Challenge,
  DashboardPayload,
  GeneratedTestSuite,
  ReferenceSolution,
  RepositoryAnalysis,
  ValidationReport,
} from "../types";
import { AnimatedPipeline, DifficultyPill, RichInlineText, StatusPill } from "./Common";

interface OverviewViewProps {
  dashboard: DashboardPayload | null;
  activeAnalysis: RepositoryAnalysis | null;
  activeChallenges: Challenge[];
  activeSolution: ReferenceSolution | null;
  activeTestSuite: GeneratedTestSuite | null;
  activeValidation: ValidationReport | null;
  onNavigate: (
    tab:
      | "overview"
      | "repositories"
      | "tutor"
      | "architecture"
      | "studio"
      | "solutions"
      | "validation"
      | "benchmarks"
      | "history"
      | "settings"
  ) => void;
  onSelectChallengeId: (id: string) => void;
}

export function OverviewView({
  dashboard,
  activeAnalysis,
  activeChallenges,
  activeSolution,
  activeTestSuite,
  activeValidation,
  onNavigate,
  onSelectChallengeId,
}: OverviewViewProps) {
  const stats = dashboard?.stats ?? {
    repositories_analyzed: 0,
    challenges_generated: 0,
    validated_solutions: 0,
    test_pass_rate: 0,
    total_tests_executed: 0,
    total_tests_passed: 0,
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
          <h1 className="cf-page-title">Your engineering workspace.</h1>
          <p className="cf-page-sub">
            Live metrics and validation telemetry backed by your CodeForge SQLite store.
          </p>
        </div>
        <button
          type="button"
          className="cf-btn-primary cf-btn-sm"
          onClick={() => onNavigate(activeAnalysis ? "studio" : "repositories")}
        >
          {activeAnalysis ? "Open Challenge Studio" : "Analyze Repository"}
          <ArrowRight size={14} />
        </button>
      </div>

      {/* Real Database Metrics */}
      <div
        style={{
          display: "grid",
          gridTemplateColumns: "repeat(auto-fit, minmax(200px, 1fr))",
          gap: 14,
          marginTop: 28,
        }}
      >
        {[
          {
            label: "Repositories Analyzed",
            value: String(stats.repositories_analyzed),
            sub: "Persisted AST snapshots",
          },
          {
            label: "Challenges Generated",
            value: String(stats.challenges_generated),
            sub: "Codebase-grounded tasks",
          },
          {
            label: "Validated Solutions",
            value: String(stats.validated_solutions),
            sub: "Verified with Pytest",
          },
          {
            label: "Test Pass Rate",
            value: `${stats.test_pass_rate}%`,
            sub: `${stats.total_tests_passed}/${stats.total_tests_executed} executed tests`,
          },
        ].map((metric) => (
          <div
            key={metric.label}
            style={{
              background: "#F5F5F7",
              border: "1px solid #E8E8ED",
              borderRadius: 14,
              padding: "18px 20px",
            }}
          >
            <div style={{ fontSize: 12.5, fontWeight: 500, color: "#6E6E73" }}>{metric.label}</div>
            <div
              style={{
                fontSize: 32,
                fontWeight: 600,
                letterSpacing: "-0.025em",
                color: "#1D1D1F",
                marginTop: 6,
              }}
            >
              {metric.value}
            </div>
            <div style={{ fontSize: 12, color: "#86868B", marginTop: 4 }}>{metric.sub}</div>
          </div>
        ))}
      </div>

      {/* Active Session Pipeline */}
      <div style={{ marginTop: 36 }}>
        <div
          style={{
            display: "flex",
            justifyContent: "space-between",
            alignItems: "center",
            marginBottom: 14,
          }}
        >
          <h2 style={{ fontSize: 17, fontWeight: 600, margin: 0 }}>Pipeline Progress</h2>
          <span style={{ fontSize: 13, color: "#6E6E73" }}>
            {activeAnalysis ? `Active repo: ${activeAnalysis.repo_name}` : "No active repository selected"}
          </span>
        </div>
        <AnimatedPipeline
          stages={[
            {
              key: "repo",
              label: "Repository",
              detail: activeAnalysis ? activeAnalysis.repo_name : "Upload ZIP or GitHub",
              done: Boolean(activeAnalysis),
            },
            {
              key: "analysis",
              label: "Analysis",
              detail: activeAnalysis ? `${activeAnalysis.total_files} files` : "AST inspection",
              done: Boolean(activeAnalysis),
            },
            {
              key: "challenges",
              label: "Challenges",
              detail: activeChallenges.length ? `${activeChallenges.length} generated` : "Generate 3 tasks",
              done: activeChallenges.length > 0,
            },
            {
              key: "solution",
              label: "Solution",
              detail: activeSolution ? `${activeSolution.file_changes.length} file(s)` : "Reference code",
              done: Boolean(activeSolution),
            },
            {
              key: "tests",
              label: "Tests",
              detail: activeTestSuite ? `${activeTestSuite.test_count} Pytest cases` : "Automated suite",
              done: Boolean(activeTestSuite),
            },
            {
              key: "validation",
              label: "Validation",
              detail: activeValidation ? activeValidation.overall_status : "Isolated execution",
              done: Boolean(activeValidation),
            },
          ]}
        />
      </div>

      <hr className="cf-divider" />

      {/* Recent Challenges & Latest Validation Activity */}
      <div
        style={{
          display: "grid",
          gridTemplateColumns: "repeat(auto-fit, minmax(340px, 1fr))",
          gap: 28,
        }}
      >
        <div>
          <div
            style={{
              display: "flex",
              justifyContent: "space-between",
              alignItems: "center",
              marginBottom: 14,
            }}
          >
            <h2 style={{ fontSize: 17, fontWeight: 600, margin: 0 }}>Recent Challenges</h2>
            <button
              type="button"
              className="cf-link-btn"
              style={{ fontSize: 13 }}
              onClick={() => onNavigate("history")}
            >
              View all
            </button>
          </div>

          {!dashboard?.recent_challenges.length ? (
            <div className="cf-surface-muted" style={{ padding: 20, fontSize: 13.5, color: "#6E6E73" }}>
              No challenges persisted yet. Load a repository in <strong>Repositories</strong> to begin.
            </div>
          ) : (
            <div className="cf-surface" style={{ overflow: "hidden" }}>
              <table className="cf-table">
                <thead>
                  <tr>
                    <th>Challenge</th>
                    <th>Level</th>
                    <th>Quality</th>
                  </tr>
                </thead>
                <tbody>
                  {dashboard.recent_challenges.slice(0, 6).map(({ challenge, quality }) => (
                    <tr
                      key={challenge.id}
                      style={{ cursor: "pointer" }}
                      onClick={() => {
                        onSelectChallengeId(challenge.id);
                        onNavigate("studio");
                      }}
                    >
                      <td>
                        <div style={{ fontWeight: 500, color: "#1D1D1F" }}>
                          <RichInlineText text={challenge.title} />
                        </div>
                        <div className="mono" style={{ fontSize: 11.5, color: "#86868B", marginTop: 2 }}>
                          {challenge.target_module}
                        </div>
                      </td>
                      <td>
                        <DifficultyPill level={challenge.difficulty_level} />
                      </td>
                      <td style={{ fontWeight: 500 }}>
                        {quality ? `${quality.total_score}/100` : "—"}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </div>

        <div>
          <div
            style={{
              display: "flex",
              justifyContent: "space-between",
              alignItems: "center",
              marginBottom: 14,
            }}
          >
            <h2 style={{ fontSize: 17, fontWeight: 600, margin: 0 }}>Latest Validation Activity</h2>
            <button
              type="button"
              className="cf-link-btn"
              style={{ fontSize: 13 }}
              onClick={() => onNavigate("validation")}
            >
              Open Validation
            </button>
          </div>

          {!dashboard?.latest_validations.length ? (
            <div className="cf-surface-muted" style={{ padding: 20, fontSize: 13.5, color: "#6E6E73" }}>
              No validation runs recorded yet.
            </div>
          ) : (
            <div className="cf-surface" style={{ overflow: "hidden" }}>
              <table className="cf-table">
                <thead>
                  <tr>
                    <th>Target</th>
                    <th>Tests</th>
                    <th>Status</th>
                  </tr>
                </thead>
                <tbody>
                  {dashboard.latest_validations.slice(0, 6).map((item, idx) => {
                    const rep = item.report;
                    const tone =
                      rep.overall_status === "VALIDATED"
                        ? "success"
                        : rep.overall_status === "PARTIAL"
                        ? "warning"
                        : "error";
                    return (
                      <tr key={`${rep.challenge_id}-${idx}`}>
                        <td>
                          <div style={{ fontWeight: 500, color: "#1D1D1F" }}>
                            <RichInlineText text={item.challenge_title} />
                          </div>
                          <div style={{ fontSize: 11.5, color: "#86868B", marginTop: 2 }}>
                            {rep.execution_mode === "docker_sandbox"
                              ? "Docker Sandbox"
                              : "Non-Sandboxed Subprocess"}{" "}
                            · {rep.duration_seconds.toFixed(2)}s
                          </div>
                        </td>
                        <td>
                          {rep.passed_tests}/{rep.total_tests}
                        </td>
                        <td>
                          <StatusPill label={rep.overall_status} tone={tone} />
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
