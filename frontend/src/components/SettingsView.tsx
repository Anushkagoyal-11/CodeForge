import React, { useEffect, useState } from "react";
import { Shield, Trash2 } from "lucide-react";
import { api } from "../api";
import type { RuntimeHealth } from "../types";
import { StatusPill } from "./Common";

export function SettingsView() {
  const [runtime, setRuntime] = useState<RuntimeHealth | null>(null);
  const [limits, setLimits] = useState<Record<string, unknown>>({});
  const [cleanupMsg, setCleanupMsg] = useState<string | null>(null);

  useEffect(() => {
    api
      .getSettings()
      .then((res) => {
        setRuntime(res.runtime);
        setLimits(res.limits);
      })
      .catch(() => {});
  }, []);

  const handleCleanup = async () => {
    setCleanupMsg(null);
    try {
      const res = await api.cleanupArtifacts(8);
      setCleanupMsg(
        `Retained ${res.kept_repos} latest repository snapshot(s); pruned ${res.removed_snapshot_dirs} older directory(s).`
      );
    } catch (err) {
      setCleanupMsg(err instanceof Error ? err.message : "Cleanup failed.");
    }
  };

  return (
    <div>
      <h1 className="cf-page-title">Settings</h1>
      <p className="cf-page-sub">
        Execution sandbox policy, AI credentials status, resource limits, and artifact retention.
      </p>

      <div
        style={{
          display: "grid",
          gridTemplateColumns: "repeat(auto-fit, minmax(300px, 1fr))",
          gap: 20,
          marginTop: 28,
        }}
      >
        <div className="cf-surface" style={{ padding: 24 }}>
          <div style={{ display: "flex", alignItems: "center", gap: 8, fontWeight: 600 }}>
            <Shield size={16} color="#0071E3" />
            <span>Runtime &amp; Sandbox Security</span>
          </div>
          <div style={{ display: "grid", gap: 12, marginTop: 16, fontSize: 13.5 }}>
            <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
              <span style={{ color: "#6E6E73" }}>Sandbox Availability</span>
              <StatusPill
                label={runtime?.docker_available ? "Docker Hardened Ready" : "Sandbox Unavailable"}
                tone={runtime?.docker_available ? "success" : "warning"}
              />
            </div>
            <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
              <span style={{ color: "#6E6E73" }}>Host Code Execution</span>
              <StatusPill label="Disabled by Default" tone="success" />
            </div>
            <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
              <span style={{ color: "#6E6E73" }}>OpenAI API Key</span>
              <StatusPill
                label={runtime?.openai_configured ? `Configured (${runtime.openai_model})` : "Not Set (Fallback Mode)"}
                tone={runtime?.openai_configured ? "accent" : "warning"}
              />
            </div>
          </div>
        </div>

        <div className="cf-surface" style={{ padding: 24 }}>
          <div style={{ fontWeight: 600 }}>Ingestion &amp; Execution Limits</div>
          <div style={{ display: "grid", gap: 10, marginTop: 16, fontSize: 13.5 }}>
            {Object.entries(limits).map(([k, v]) => (
              <div key={k} style={{ display: "flex", justifyContent: "space-between" }}>
                <span className="mono" style={{ fontSize: 12.5, color: "#6E6E73" }}>
                  {k}
                </span>
                <span className="mono" style={{ fontSize: 12.5, fontWeight: 600 }}>
                  {String(v)}
                </span>
              </div>
            ))}
          </div>
        </div>
      </div>

      <div className="cf-surface" style={{ padding: 24, marginTop: 22 }}>
        <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: 16, flexWrap: "wrap" }}>
          <div>
            <div style={{ fontWeight: 600, fontSize: 15 }}>Artifact Retention &amp; Cleanup</div>
            <div style={{ fontSize: 13.5, color: "#6E6E73", marginTop: 4 }}>
              Prune older extracted repository snapshot directories on disk while retaining recent snapshots and SQLite history.
            </div>
          </div>
          <button type="button" className="cf-btn-secondary" onClick={handleCleanup}>
            <Trash2 size={14} />
            Prune Old Snapshots
          </button>
        </div>
        {cleanupMsg && (
          <div style={{ marginTop: 12, fontSize: 13, color: "#1B6E39" }}>{cleanupMsg}</div>
        )}
      </div>
    </div>
  );
}
