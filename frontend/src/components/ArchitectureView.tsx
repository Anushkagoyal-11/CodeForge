import React, { useEffect, useState } from "react";
import { ArrowRight, GitMerge, Network } from "lucide-react";
import { api } from "../api";
import type { RepositoryAnalysis } from "../types";
import { StatusPill } from "./Common";

interface ArchitectureViewProps {
  analysis: RepositoryAnalysis | null;
  onGoToRepositories: () => void;
}

export function ArchitectureView({ analysis, onGoToRepositories }: ArchitectureViewProps) {
  const [edgeFilter, setEdgeFilter] = useState<string>("all");
  const [confidenceFilter, setConfidenceFilter] = useState<"all" | "verified" | "inferred">("all");
  const [symbolQuery, setSymbolQuery] = useState("");
  const [impactData, setImpactData] = useState<{
    target: string;
    direct_callers: { caller_name: string; file_path: string; line: number; confidence: string }[];
    affected_files: string[];
    associated_tests: { test_name: string; file_path: string; line: number }[];
  } | null>(null);
  const [flows, setFlows] = useState<{ symbol: string; confidence: string; line?: number }[][]>([]);
  const [hierarchies, setHierarchies] = useState<
    { subclass: string; file_path: string; base: string; confidence: string }[]
  >([]);

  useEffect(() => {
    if (!analysis) return;
    api
      .getRepositoryGraph(analysis.repo_id)
      .then((res) => setHierarchies(res.hierarchies))
      .catch(() => {});
  }, [analysis]);

  if (!analysis) {
    return (
      <div>
        <h1 className="cf-page-title">Architecture Explorer</h1>
        <p className="cf-page-sub">
          Analyze a repository first to inspect its Knowledge Graph, callers, and execution flows.
        </p>
        <div className="cf-surface-muted" style={{ padding: 28, marginTop: 24 }}>
          <button type="button" className="cf-btn-primary cf-btn-sm" onClick={onGoToRepositories}>
            Go to Repositories
            <ArrowRight size={14} />
          </button>
        </div>
      </div>
    );
  }

  const graph = analysis.knowledge_graph;
  const nodes = graph?.nodes ?? [];
  const edges = graph?.edges ?? [];

  const visibleEdges = edges.filter((e) => {
    if (edgeFilter !== "all" && e.edge_type !== edgeFilter) return false;
    if (confidenceFilter !== "all" && e.confidence !== confidenceFilter) return false;
    return true;
  });

  // Select up to 18 prominent nodes for clean non-cluttered Apple-style SVG diagram
  const displayedNodes = nodes
    .filter((n) => n.kind !== "external_module")
    .slice(0, 18);
  const displayedIds = new Set(displayedNodes.map((n) => n.id));
  const diagramEdges = visibleEdges
    .filter((e) => displayedIds.has(e.source) && displayedIds.has(e.target))
    .slice(0, 32);

  // Arrange nodes deterministically in a clean multi-column layout by kind
  const colMap: Record<string, number> = {
    module: 0,
    test: 0,
    class: 1,
    struct: 1,
    interface: 1,
    type: 1,
    function: 2,
    method: 2,
  };
  const colCounts = [0, 0, 0];
  const positions: Record<string, { x: number; y: number }> = {};
  displayedNodes.forEach((n) => {
    const col = colMap[n.kind] ?? 1;
    const row = colCounts[col]++;
    positions[n.id] = {
      x: 110 + col * 270,
      y: 44 + row * 48,
    };
  });
  const svgHeight = Math.max(260, Math.max(...colCounts) * 50 + 50);

  const handleTraceImpact = async (sym: string) => {
    const clean = sym.trim();
    if (!clean) return;
    try {
      const res = await api.getRepositoryGraph(analysis.repo_id, clean);
      setImpactData(res.impact ?? null);
      setFlows(res.flows ?? []);
    } catch {
      setImpactData(null);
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
          <h1 className="cf-page-title">Architecture Explorer</h1>
          <p className="cf-page-sub">
            Static Knowledge Graph for{" "}
            <span className="mono" style={{ color: "#1D1D1F" }}>
              {analysis.repo_name}
            </span>{" "}
            — {nodes.length} nodes, {edges.length} relationships.
          </p>
        </div>
        <div style={{ display: "flex", gap: 8 }}>
          <StatusPill label={`${edges.filter((e) => e.confidence === "verified").length} Verified`} tone="success" />
          <StatusPill label={`${edges.filter((e) => e.confidence === "inferred").length} Inferred`} tone="warning" />
        </div>
      </div>

      {/* Filters & Impact Tracer */}
      <div
        className="cf-surface-muted"
        style={{
          padding: "16px 20px",
          marginTop: 24,
          display: "grid",
          gridTemplateColumns: "180px 180px minmax(200px, 1fr) auto",
          gap: 12,
          alignItems: "end",
        }}
      >
        <div>
          <label style={{ display: "block", fontSize: 12, color: "#6E6E73", marginBottom: 6 }}>
            Relationship Type
          </label>
          <select className="cf-input" value={edgeFilter} onChange={(e) => setEdgeFilter(e.target.value)}>
            <option value="all">All edges</option>
            <option value="contains">contains</option>
            <option value="imports">imports</option>
            <option value="depends_on">depends_on</option>
            <option value="calls">calls</option>
            <option value="inherits">inherits</option>
            <option value="covers">covers</option>
          </select>
        </div>

        <div>
          <label style={{ display: "block", fontSize: 12, color: "#6E6E73", marginBottom: 6 }}>
            Confidence
          </label>
          <select
            className="cf-input"
            value={confidenceFilter}
            onChange={(e) => setConfidenceFilter(e.target.value as "all" | "verified" | "inferred")}
          >
            <option value="all">Verified &amp; Inferred</option>
            <option value="verified">Verified only</option>
            <option value="inferred">Inferred only</option>
          </select>
        </div>

        <div>
          <label style={{ display: "block", fontSize: 12, color: "#6E6E73", marginBottom: 6 }}>
            Trace Symbol Callers &amp; Impact
          </label>
          <input
            type="text"
            className="cf-input"
            placeholder="Enter function or class name…"
            value={symbolQuery}
            onChange={(e) => setSymbolQuery(e.target.value)}
          />
        </div>

        <button
          type="button"
          className="cf-btn-primary cf-btn-sm"
          style={{ height: 40 }}
          onClick={() => handleTraceImpact(symbolQuery)}
        >
          <GitMerge size={14} />
          Trace Impact
        </button>
      </div>

      {/* SVG Graph Canvas */}
      <div className="cf-surface" style={{ padding: 20, marginTop: 22, overflowX: "auto" }}>
        <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: 12 }}>
          <div style={{ display: "flex", alignItems: "center", gap: 8, fontSize: 14, fontWeight: 600 }}>
            <Network size={16} color="#0071E3" />
            <span>Repository Knowledge Graph (Modules → Classes → Functions)</span>
          </div>
          <span style={{ fontSize: 12, color: "#6E6E73" }}>
            Click any node to inspect its callers, affected files, and tests
          </span>
        </div>

        <svg width="780" height={svgHeight} viewBox={`0 0 780 ${svgHeight}`} style={{ width: "100%", height: "auto" }}>
          {diagramEdges.map((edge, idx) => {
            const p1 = positions[edge.source];
            const p2 = positions[edge.target];
            if (!p1 || !p2) return null;
            return (
              <line
                key={idx}
                x1={p1.x + 70}
                y1={p1.y}
                x2={p2.x - 70}
                y2={p2.y}
                stroke={edge.confidence === "verified" ? "#0071E3" : "#D2D2D7"}
                strokeWidth={edge.confidence === "verified" ? 1.4 : 1.1}
                strokeDasharray={edge.confidence === "inferred" ? "4 3" : undefined}
                opacity={0.7}
              />
            );
          })}
          {displayedNodes.map((node) => {
            const pos = positions[node.id];
            if (!pos) return null;
            const fill =
              node.kind === "module" || node.kind === "test"
                ? "#F5F5F7"
                : node.kind === "class" || node.kind === "interface"
                ? "#EEF5FD"
                : "#FFFFFF";
            return (
              <g
                key={node.id}
                style={{ cursor: "pointer" }}
                onClick={() => {
                  setSymbolQuery(node.name);
                  handleTraceImpact(node.name);
                }}
              >
                <rect
                  x={pos.x - 82}
                  y={pos.y - 16}
                  width={164}
                  height={32}
                  rx={9}
                  fill={fill}
                  stroke="#D2D2D7"
                />
                <text
                  x={pos.x}
                  y={pos.y + 4}
                  textAnchor="middle"
                  fontSize="11.5"
                  fontFamily="Geist Mono, monospace"
                  fill="#1D1D1F"
                >
                  {node.name.length > 18 ? node.name.slice(0, 17) + "…" : node.name}
                </text>
              </g>
            );
          })}
        </svg>
      </div>

      {/* Impact + Flows + Class Hierarchies */}
      <div
        style={{
          display: "grid",
          gridTemplateColumns: "repeat(auto-fit, minmax(300px, 1fr))",
          gap: 20,
          marginTop: 22,
        }}
      >
        <div className="cf-surface" style={{ padding: 20 }}>
          <h3 style={{ fontSize: 15, fontWeight: 600, margin: "0 0 12px" }}>
            {impactData ? `Impact Analysis: ${impactData.target}` : "Impact & Flow Tracer"}
          </h3>
          {impactData ? (
            <div style={{ fontSize: 13, lineHeight: 1.6 }}>
              <div>
                <strong>Direct Callers ({impactData.direct_callers.length}):</strong>
                <ul style={{ margin: "6px 0", paddingLeft: 18 }}>
                  {impactData.direct_callers.map((c, i) => (
                    <li key={i} className="mono" style={{ fontSize: 12 }}>
                      {c.caller_name} ({c.file_path}:{c.line}) [{c.confidence}]
                    </li>
                  ))}
                  {impactData.direct_callers.length === 0 && <li>No static callers found.</li>}
                </ul>
              </div>
              <div style={{ marginTop: 10 }}>
                <strong>Affected Files:</strong>{" "}
                <span className="mono" style={{ fontSize: 12 }}>
                  {impactData.affected_files.join(", ") || "None"}
                </span>
              </div>
              <div style={{ marginTop: 10 }}>
                <strong>Associated Tests ({impactData.associated_tests.length}):</strong>{" "}
                <span className="mono" style={{ fontSize: 12 }}>
                  {impactData.associated_tests.map((t) => t.test_name).join(", ") || "None"}
                </span>
              </div>
              {flows.length > 0 && (
                <div style={{ marginTop: 10 }}>
                  <strong>Execution Flows:</strong>
                  {flows.map((fl, i) => (
                    <div key={i} className="mono" style={{ fontSize: 11.5, color: "#0071E3", marginTop: 4 }}>
                      {fl.map((s) => s.symbol).join(" → ")}
                    </div>
                  ))}
                </div>
              )}
            </div>
          ) : (
            <div style={{ fontSize: 13.5, color: "#6E6E73" }}>
              Click a node in the graph or enter a symbol name above to inspect callers, tests, and
              execution flows.
            </div>
          )}
        </div>

        <div className="cf-surface" style={{ padding: 20 }}>
          <h3 style={{ fontSize: 15, fontWeight: 600, margin: "0 0 12px" }}>
            Class Hierarchies ({hierarchies.length})
          </h3>
          {hierarchies.length === 0 ? (
            <div style={{ fontSize: 13.5, color: "#6E6E73" }}>
              No explicit class inheritance edges detected in this repository.
            </div>
          ) : (
            <table className="cf-table">
              <thead>
                <tr>
                  <th>Class</th>
                  <th>Inherits</th>
                  <th>Confidence</th>
                </tr>
              </thead>
              <tbody>
                {hierarchies.slice(0, 12).map((h, i) => (
                  <tr key={i}>
                    <td className="mono" style={{ fontSize: 12 }}>
                      {h.subclass}
                    </td>
                    <td className="mono" style={{ fontSize: 12 }}>
                      {h.base}
                    </td>
                    <td>
                      <StatusPill
                        label={h.confidence}
                        tone={h.confidence === "verified" ? "success" : "warning"}
                      />
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
        </div>
      </div>
    </div>
  );
}
