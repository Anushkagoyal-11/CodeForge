import React, { useRef, useState } from "react";
import { ArrowRight, FolderGit2, Layers, Upload } from "lucide-react";
import { api } from "../api";
import type { RepositoryAnalysis, RepositorySummary } from "../types";
import { RichInlineText, StatusPill } from "./Common";

interface RepositoriesViewProps {
  analysis: RepositoryAnalysis | null;
  repositories: RepositorySummary[];
  onAnalysisLoaded: (analysis: RepositoryAnalysis) => Promise<void> | void;
  onGoToStudio: () => void;
}

export function RepositoriesView({
  analysis,
  repositories,
  onAnalysisLoaded,
  onGoToStudio,
}: RepositoriesViewProps) {
  const [githubUrl, setGithubUrl] = useState("");
  const [loading, setLoading] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [statusMsg, setStatusMsg] = useState<string | null>(null);
  const fileRef = useRef<HTMLInputElement>(null);

  const handleLoadSample = async () => {
    setError(null);
    setStatusMsg(null);
    setLoading("sample");
    try {
      const res = await api.ingestSample();
      await onAnalysisLoaded(res.analysis);
      setStatusMsg(`Loaded bundled sample '${res.analysis.repo_name}'. Click 'Generate Challenges' to create tasks.`);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load sample repository.");
    } finally {
      setLoading(null);
    }
  };

  const handleGitHub = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    setStatusMsg(null);
    setLoading("github");
    try {
      const res = await api.ingestGitHub(githubUrl);
      await onAnalysisLoaded(res.analysis);
      setStatusMsg(`Cloned and analyzed '${res.analysis.repo_name}' (${res.analysis.total_files} files). Click 'Generate Challenges' to create tasks for this repo.`);
      setGithubUrl("");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to clone GitHub repository.");
    } finally {
      setLoading(null);
    }
  };

  const handleZipChange = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file) return;
    setError(null);
    setStatusMsg(null);
    setLoading("zip");
    try {
      const res = await api.ingestZip(file);
      await onAnalysisLoaded(res.analysis);
      setStatusMsg(`Extracted and analyzed '${res.analysis.repo_name}' (${res.analysis.total_files} files). Click 'Generate Challenges' to create tasks for this repo.`);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to extract ZIP archive.");
    } finally {
      setLoading(null);
      if (fileRef.current) fileRef.current.value = "";
    }
  };

  const handleSelectExisting = async (repoId: string) => {
    if (!repoId) return;
    setError(null);
    setStatusMsg(null);
    setLoading("existing");
    try {
      const res = await api.getRepository(repoId);
      await onAnalysisLoaded(res.analysis);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load saved analysis.");
    } finally {
      setLoading(null);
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
          <h1 className="cf-page-title">Repositories</h1>
          <p className="cf-page-sub">
            Ingest a ZIP archive, clone a public GitHub repository, or analyze the bundled TaskFlow
            sample project.
          </p>
        </div>
        {analysis && (
          <button type="button" className="cf-btn-primary cf-btn-sm" onClick={onGoToStudio}>
            Continue to Challenge Studio
            <ArrowRight size={14} />
          </button>
        )}
      </div>

      {error && (
        <div
          style={{
            marginTop: 20,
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

      {statusMsg && (
        <div
          style={{
            marginTop: 20,
            padding: "12px 16px",
            borderRadius: 12,
            background: "#EEF8F1",
            border: "1px solid #C3E6CE",
            color: "#1B6E39",
            fontSize: 13.5,
            display: "flex",
            alignItems: "center",
            justifyContent: "space-between",
            gap: 12,
            flexWrap: "wrap",
          }}
        >
          <span>{statusMsg}</span>
          <button type="button" className="cf-btn-primary cf-btn-sm" onClick={onGoToStudio}>
            Generate Challenges
            <ArrowRight size={14} />
          </button>
        </div>
      )}

      {/* Clean 3-option Ingestion Bar */}
      <div
        style={{
          display: "grid",
          gridTemplateColumns: "repeat(auto-fit, minmax(260px, 1fr))",
          gap: 16,
          marginTop: 28,
        }}
      >
        <div className="cf-surface" style={{ padding: 22 }}>
          <div style={{ display: "flex", alignItems: "center", gap: 8, fontWeight: 600 }}>
            <Upload size={16} color="#0071E3" />
            <span>Upload ZIP Archive</span>
          </div>
          <p style={{ fontSize: 13, color: "#6E6E73", margin: "8px 0 16px", lineHeight: 1.5 }}>
            Validates archive integrity, blocks path traversal, and scrubs secrets before AST scan.
          </p>
          <input
            ref={fileRef}
            type="file"
            accept=".zip"
            onChange={handleZipChange}
            style={{ display: "none" }}
          />
          <button
            type="button"
            className="cf-btn-secondary"
            disabled={loading !== null}
            onClick={() => fileRef.current?.click()}
          >
            {loading === "zip" ? "Extracting & Analyzing…" : "Choose .zip File"}
          </button>
        </div>

        <form className="cf-surface" style={{ padding: 22 }} onSubmit={handleGitHub}>
          <div style={{ display: "flex", alignItems: "center", gap: 8, fontWeight: 600 }}>
            <FolderGit2 size={16} color="#0071E3" />
            <span>Public GitHub URL</span>
          </div>
          <p style={{ fontSize: 13, color: "#6E6E73", margin: "8px 0 12px", lineHeight: 1.5 }}>
            Shallow clone (<code className="cf-inline-code">depth=1</code>) from any public{" "}
            <code className="cf-inline-code">github.com</code> repository.
          </p>
          <div style={{ display: "flex", flexDirection: "column", gap: 10 }}>
            <input
              type="url"
              className="cf-input"
              placeholder="https://github.com/owner/repo"
              value={githubUrl}
              onChange={(e) => setGithubUrl(e.target.value)}
              required
            />
            <button
              type="submit"
              className="cf-btn-secondary"
              style={{ alignSelf: "flex-start" }}
              disabled={loading !== null}
            >
              {loading === "github" ? "Cloning…" : "Clone Repository"}
            </button>
          </div>
        </form>

        <div className="cf-surface" style={{ padding: 22 }}>
          <div style={{ display: "flex", alignItems: "center", gap: 8, fontWeight: 600 }}>
            <Layers size={16} color="#0071E3" />
            <span>Bundled Sample Project</span>
          </div>
          <p style={{ fontSize: 13, color: "#6E6E73", margin: "8px 0 16px", lineHeight: 1.5 }}>
            Analyze the included <span className="mono">taskflow</span> scheduling &amp; billing
            codebase in an isolated snapshot.
          </p>
          <button
            type="button"
            className="cf-btn-primary cf-btn-sm"
            disabled={loading !== null}
            onClick={handleLoadSample}
          >
            {loading === "sample" ? "Analyzing Sample…" : "Load Sample Repository"}
          </button>
        </div>
      </div>

      {repositories.length > 0 && (
        <div style={{ marginTop: 20, display: "flex", alignItems: "center", gap: 12, flexWrap: "wrap" }}>
          <span style={{ fontSize: 13, color: "#6E6E73" }}>Or switch to a saved snapshot:</span>
          <select
            className="cf-input"
            style={{ width: "auto", minWidth: 260, height: 36 }}
            value={analysis?.repo_id ?? ""}
            onChange={(e) => handleSelectExisting(e.target.value)}
          >
            <option value="" disabled>
              Select saved repository…
            </option>
            {repositories.map((r) => (
              <option key={r.repo_id} value={r.repo_id}>
                {r.name} ({r.primary_language} · {r.total_files} files)
              </option>
            ))}
          </select>
        </div>
      )}

      {/* Structured Analysis Report */}
      {analysis && (
        <div style={{ marginTop: 36 }}>
          <hr className="cf-divider" />
          <div
            style={{
              display: "flex",
              justifyContent: "space-between",
              alignItems: "center",
              flexWrap: "wrap",
              gap: 12,
            }}
          >
            <div>
              <div style={{ fontSize: 12, color: "#86868B", fontWeight: 600, textTransform: "uppercase" }}>
                Repository Analysis Report
              </div>
              <h2 style={{ fontSize: 24, fontWeight: 600, letterSpacing: "-0.02em", margin: "4px 0 0" }}>
                {analysis.repo_name}
              </h2>
            </div>
            <div style={{ display: "flex", gap: 8, flexWrap: "wrap" }}>
              <StatusPill label={analysis.primary_language} tone="accent" />
              {analysis.commit_hash && (
                <StatusPill label={`commit ${analysis.commit_hash.slice(0, 8)}`} />
              )}
              {analysis.language_support &&
                Object.entries(analysis.language_support).map(([lang, level]) => (
                  <StatusPill
                    key={`support-${lang}`}
                    label={`${lang}: ${level}`}
                    tone={level === "full" ? "success" : level === "partial" ? "warning" : "neutral"}
                  />
                ))}
              {analysis.frameworks.map((fw) => (
                <StatusPill key={fw} label={fw} />
              ))}
            </div>
          </div>

          {analysis.warnings.map((w) => (
            <div
              key={w}
              style={{
                marginTop: 14,
                padding: "10px 14px",
                borderRadius: 10,
                background: "#FFF8EB",
                border: "1px solid #F0D7A8",
                color: "#8C5A00",
                fontSize: 13,
              }}
            >
              {w}
            </div>
          ))}

          <div
            style={{
              display: "grid",
              gridTemplateColumns: "repeat(auto-fit, minmax(170px, 1fr))",
              gap: 12,
              marginTop: 22,
            }}
          >
            {[
              { label: "Total Files", val: String(analysis.total_files) },
              { label: "Total Lines", val: String(analysis.total_lines) },
              { label: "Python Modules", val: String(analysis.modules.length) },
              { label: "Test Files", val: String(analysis.test_files.length) },
            ].map((s) => (
              <div key={s.label} className="cf-surface-muted" style={{ padding: "14px 16px" }}>
                <div style={{ fontSize: 12, color: "#6E6E73" }}>{s.label}</div>
                <div style={{ fontSize: 24, fontWeight: 600, marginTop: 4 }}>{s.val}</div>
              </div>
            ))}
          </div>

          <div
            style={{
              display: "grid",
              gridTemplateColumns: "repeat(auto-fit, minmax(340px, 1fr))",
              gap: 24,
              marginTop: 28,
            }}
          >
            <div>
              <h3 style={{ fontSize: 15, fontWeight: 600, margin: "0 0 12px" }}>Directory Structure</h3>
              <pre className="cf-code-block">{analysis.directory_tree}</pre>

              <h3 style={{ fontSize: 15, fontWeight: 600, margin: "24px 0 10px" }}>
                Dependencies ({analysis.dependencies.length})
              </h3>
              <div style={{ display: "flex", gap: 6, flexWrap: "wrap" }}>
                {analysis.dependencies.length ? (
                  analysis.dependencies.map((d) => <StatusPill key={d} label={d} />)
                ) : (
                  <span style={{ fontSize: 13, color: "#6E6E73" }}>Standard Library only</span>
                )}
              </div>
            </div>

            <div>
              <h3 style={{ fontSize: 15, fontWeight: 600, margin: "0 0 12px" }}>
                Existing Features Detected
              </h3>
              <div className="cf-surface" style={{ padding: "16px 20px" }}>
                <ul style={{ margin: 0, paddingLeft: 18, fontSize: 13.5, lineHeight: 1.65 }}>
                  {analysis.existing_features.map((feat, i) => (
                    <li key={i} style={{ marginBottom: 4 }}>
                      <RichInlineText text={feat} />
                    </li>
                  ))}
                </ul>
              </div>

              <h3 style={{ fontSize: 15, fontWeight: 600, margin: "24px 0 12px" }}>
                Feature Development Opportunities
              </h3>
              <div style={{ display: "grid", gap: 10 }}>
                {analysis.feature_opportunities.map((opp, idx) => (
                  <div key={idx} className="cf-surface-muted" style={{ padding: "13px 16px" }}>
                    <div style={{ display: "flex", justifyContent: "space-between", gap: 8 }}>
                      <span style={{ fontSize: 13, fontWeight: 600 }}>{opp.area}</span>
                      <span className="mono" style={{ fontSize: 11.5, color: "#0071E3" }}>
                        {opp.target}
                      </span>
                    </div>
                    <div style={{ fontSize: 13, color: "#6E6E73", marginTop: 4 }}>
                      <RichInlineText text={opp.description} />
                    </div>
                  </div>
                ))}
              </div>
            </div>
          </div>

          <h3 style={{ fontSize: 15, fontWeight: 600, margin: "32px 0 12px" }}>
            AST Symbol Inventory
          </h3>
          <div className="cf-surface" style={{ overflowX: "auto" }}>
            <table className="cf-table">
              <thead>
                <tr>
                  <th>Module</th>
                  <th>Role</th>
                  <th>Lines</th>
                  <th>Classes</th>
                  <th>Top-Level Functions</th>
                </tr>
              </thead>
              <tbody>
                {analysis.modules.map((mod) => (
                  <tr key={mod.path}>
                    <td className="mono" style={{ fontSize: 12.5 }}>
                      {mod.path}
                    </td>
                    <td>
                      <StatusPill
                        label={mod.is_test ? "Test" : "Source"}
                        tone={mod.is_test ? "neutral" : "accent"}
                      />
                    </td>
                    <td>{mod.lines}</td>
                    <td className="mono" style={{ fontSize: 12 }}>
                      {mod.classes.map((c) => c.name).join(", ") || "—"}
                    </td>
                    <td className="mono" style={{ fontSize: 12 }}>
                      {mod.functions.map((f) => f.name).join(", ") || "—"}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}
    </div>
  );
}
