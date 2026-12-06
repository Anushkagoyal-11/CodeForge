import React, { useEffect, useState } from "react";
import { motion } from "motion/react";
import {
  ArrowRight,
  BookOpen,
  CheckCircle2,
  ChevronDown,
  ChevronRight,
  FileCode2,
  MessageSquare,
  Search,
  Send,
} from "lucide-react";
import { api } from "../api";
import type { LearningPathPayload, RepositoryAnalysis, TutorResponsePayload } from "../types";
import { RichInlineText, StatusPill } from "./Common";

const APPLE_EASE: [number, number, number, number] = [0.22, 1, 0.36, 1];

interface TutorViewProps {
  analysis: RepositoryAnalysis | null;
  onGoToRepositories: () => void;
  onGoToStudio: () => void;
}

interface ChatEntry {
  role: "user" | "assistant";
  content: string;
  citations?: TutorResponsePayload["citations"];
  verified_facts?: string[];
  inferences?: string[];
  follow_up_questions?: string[];
  mode?: string;
}

const DEFAULT_QUESTIONS = [
  "What does this project do?",
  "Explain the complete architecture.",
  "Which modules are most important?",
  "Which tests cover this functionality?",
  "What could be affected if I modify the primary module?",
];

export function TutorView({ analysis, onGoToRepositories, onGoToStudio }: TutorViewProps) {
  const [centerTab, setCenterTab] = useState<"tutor" | "learn">("tutor");
  const [fileQuery, setFileQuery] = useState("");
  const [expandedModules, setExpandedModules] = useState<Record<string, boolean>>({});
  const [selectedFile, setSelectedFile] = useState<string>("");
  const [fileContent, setFileContent] = useState<{ path: string; content: string; lines: number } | null>(null);

  const [messages, setMessages] = useState<ChatEntry[]>([]);
  const [questionInput, setQuestionInput] = useState("");
  const [asking, setAsking] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const [learningPath, setLearningPath] = useState<LearningPathPayload | null>(null);
  const [selectedAnswers, setSelectedAnswers] = useState<Record<number, string>>({});

  useEffect(() => {
    if (!analysis) return;
    const initialFile = analysis.important_files[0] ?? analysis.modules[0]?.path ?? "";
    setSelectedFile(initialFile);
    setMessages([]);
    setLearningPath(null);

    api
      .getTutorHistory(analysis.repo_id)
      .then((res) => {
        setMessages(
          res.messages.map((m) => ({
            role: m.role,
            content: m.content,
            citations: m.metadata?.citations,
            verified_facts: m.metadata?.verified_facts,
            inferences: m.metadata?.inferences,
            follow_up_questions: m.metadata?.follow_up_questions,
            mode: m.metadata?.mode,
          }))
        );
      })
      .catch(() => {});

    api
      .getLearningPath(analysis.repo_id)
      .then((res) => setLearningPath(res.learning_path))
      .catch(() => {});
  }, [analysis]);

  useEffect(() => {
    if (!analysis || !selectedFile) {
      setFileContent(null);
      return;
    }
    api
      .getRepositoryFile(analysis.repo_id, selectedFile)
      .then((res) => setFileContent(res))
      .catch(() => setFileContent(null));
  }, [analysis, selectedFile]);

  if (!analysis) {
    return (
      <div>
        <h1 className="cf-page-title">Repository Tutor</h1>
        <p className="cf-page-sub">
          Connect a repository first to explore its architecture, trace functions, and follow a
          guided learning path.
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

  const handleAsk = async (qText?: string) => {
    const query = (qText ?? questionInput).trim();
    if (!query || asking) return;
    setError(null);
    setAsking(true);
    setMessages((prev) => [...prev, { role: "user", content: query }]);
    if (!qText) setQuestionInput("");
    try {
      const res = await api.askTutor(analysis.repo_id, query, selectedFile || undefined);
      const r = res.response;
      setMessages((prev) => [
        ...prev,
        {
          role: "assistant",
          content: r.answer_markdown,
          citations: r.citations,
          verified_facts: r.verified_facts,
          inferences: r.inferences,
          follow_up_questions: r.follow_up_questions,
          mode: r.mode,
        },
      ]);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to answer question.");
    } finally {
      setAsking(false);
    }
  };

  const toggleStageDone = async (stageNum: number) => {
    if (!learningPath) return;
    const current = learningPath.stages.filter((s) => s.completed).map((s) => s.stage);
    const next = current.includes(stageNum)
      ? current.filter((n) => n !== stageNum)
      : [...current, stageNum];
    try {
      const res = await api.saveLearningProgress(analysis.repo_id, next);
      setLearningPath(res.learning_path);
    } catch {
      // ignore
    }
  };

  const filteredModules = analysis.modules.filter((m) =>
    fileQuery.trim() ? m.path.toLowerCase().includes(fileQuery.trim().toLowerCase()) : true
  );
  const activeMod = analysis.modules.find((m) => m.path === selectedFile);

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
          <h1 className="cf-page-title">Repository Tutor</h1>
          <p className="cf-page-sub">
            Code-grounded architecture Q&amp;A and guided learning for{" "}
            <span className="mono" style={{ color: "#1D1D1F" }}>
              {analysis.repo_name}
            </span>
            .
          </p>
        </div>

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
              { id: "tutor", label: "Repository Tutor", icon: MessageSquare },
              { id: "learn", label: "Teach Me This Repository", icon: BookOpen },
            ] as const
          ).map((tab) => {
            const active = centerTab === tab.id;
            const Icon = tab.icon;
            return (
              <button
                key={tab.id}
                type="button"
                onClick={() => setCenterTab(tab.id)}
                style={{
                  position: "relative",
                  display: "inline-flex",
                  alignItems: "center",
                  gap: 6,
                  padding: "6px 14px",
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
                    layoutId="tutor-mode-tab"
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
                <span style={{ position: "relative", zIndex: 1, display: "inline-flex", alignItems: "center", gap: 6 }}>
                  <Icon size={14} />
                  {tab.label}
                </span>
              </button>
            );
          })}
        </div>
      </div>

      {/* 3-Panel Responsive Layout */}
      <div
        style={{
          display: "grid",
          gridTemplateColumns: "minmax(220px, 260px) minmax(0, 1.35fr) minmax(260px, 340px)",
          gap: 18,
          marginTop: 24,
          alignItems: "start",
        }}
      >
        {/* LEFT: File & Symbol Explorer */}
        <div className="cf-surface" style={{ padding: 14, maxHeight: "74vh", overflowY: "auto" }}>
          <div style={{ position: "relative", marginBottom: 12 }}>
            <Search
              size={14}
              color="#86868B"
              style={{ position: "absolute", left: 10, top: 10, pointerEvents: "none" }}
            />
            <input
              type="text"
              className="cf-input"
              placeholder="Search files…"
              style={{ height: 34, paddingLeft: 30, fontSize: 13 }}
              value={fileQuery}
              onChange={(e) => setFileQuery(e.target.value)}
            />
          </div>

          <div style={{ fontSize: 11, fontWeight: 600, color: "#86868B", textTransform: "uppercase", marginBottom: 6 }}>
            Modules ({filteredModules.length})
          </div>
          <div style={{ display: "flex", flexDirection: "column", gap: 3 }}>
            {filteredModules.map((mod) => {
              const isSelected = selectedFile === mod.path;
              const isExpanded = Boolean(expandedModules[mod.path]);
              const hasSyms = mod.classes.length > 0 || mod.functions.length > 0;
              return (
                <div key={mod.path}>
                  <div style={{ display: "flex", alignItems: "center", gap: 2 }}>
                    {hasSyms ? (
                      <button
                        type="button"
                        onClick={() =>
                          setExpandedModules((p) => ({ ...p, [mod.path]: !p[mod.path] }))
                        }
                        style={{
                          background: "none",
                          border: "none",
                          padding: 3,
                          cursor: "pointer",
                          color: "#86868B",
                        }}
                      >
                        {isExpanded ? <ChevronDown size={13} /> : <ChevronRight size={13} />}
                      </button>
                    ) : (
                      <span style={{ width: 19 }} />
                    )}
                    <button
                      type="button"
                      onClick={() => setSelectedFile(mod.path)}
                      className="mono"
                      style={{
                        flex: 1,
                        textAlign: "left",
                        border: "none",
                        borderRadius: 7,
                        padding: "5px 8px",
                        fontSize: 12,
                        cursor: "pointer",
                        background: isSelected ? "#F5F5F7" : "transparent",
                        color: isSelected ? "#0071E3" : "#1D1D1F",
                        fontWeight: isSelected ? 600 : 400,
                        overflow: "hidden",
                        textOverflow: "ellipsis",
                        whiteSpace: "nowrap",
                      }}
                      title={mod.path}
                    >
                      {mod.path}
                    </button>
                  </div>

                  {isExpanded && hasSyms && (
                    <div style={{ paddingLeft: 24, display: "flex", flexDirection: "column", gap: 2, marginTop: 2, marginBottom: 4 }}>
                      {mod.classes.map((c) => (
                        <button
                          key={c.name}
                          type="button"
                          onClick={() => {
                            setSelectedFile(mod.path);
                            setQuestionInput(`Explain class ${c.name} in ${mod.path}`);
                          }}
                          className="mono"
                          style={{
                            textAlign: "left",
                            border: "none",
                            background: "none",
                            padding: "2px 4px",
                            fontSize: 11.5,
                            color: "#6E6E73",
                            cursor: "pointer",
                          }}
                        >
                          class {c.name}
                        </button>
                      ))}
                      {mod.functions.slice(0, 10).map((f) => (
                        <button
                          key={f.name}
                          type="button"
                          onClick={() => {
                            setSelectedFile(mod.path);
                            setQuestionInput(`Explain ${f.name} in ${mod.path} line by line`);
                          }}
                          className="mono"
                          style={{
                            textAlign: "left",
                            border: "none",
                            background: "none",
                            padding: "2px 4px",
                            fontSize: 11.5,
                            color: "#6E6E73",
                            cursor: "pointer",
                          }}
                        >
                          def {f.name}()
                        </button>
                      ))}
                    </div>
                  )}
                </div>
              );
            })}
          </div>
        </div>

        {/* CENTER: Grounded Conversation OR Teach Me Learning Path */}
        <div className="cf-surface" style={{ padding: 20 }}>
          {centerTab === "tutor" ? (
            <div>
              <div style={{ display: "flex", gap: 6, flexWrap: "wrap", marginBottom: 14 }}>
                {DEFAULT_QUESTIONS.map((q) => (
                  <button
                    key={q}
                    type="button"
                    className="cf-btn-secondary"
                    style={{ padding: "5px 11px", fontSize: 12 }}
                    onClick={() => handleAsk(q)}
                  >
                    {q}
                  </button>
                ))}
              </div>

              {error && (
                <div
                  style={{
                    marginBottom: 12,
                    padding: "10px 14px",
                    borderRadius: 10,
                    background: "#FEF0EF",
                    color: "#B82B25",
                    fontSize: 13,
                  }}
                >
                  {error}
                </div>
              )}

              <div
                style={{
                  display: "flex",
                  flexDirection: "column",
                  gap: 14,
                  maxHeight: "48vh",
                  overflowY: "auto",
                  paddingRight: 4,
                }}
              >
                {messages.length === 0 ? (
                  <div className="cf-surface-muted" style={{ padding: 20, fontSize: 13.5, color: "#6E6E73" }}>
                    Ask anything about <strong style={{ color: "#1D1D1F" }}>{analysis.repo_name}</strong>.
                    Responses cite exact files, line numbers, verified AST facts, and Knowledge Graph callers.
                  </div>
                ) : (
                  messages.map((msg, idx) => (
                    <div
                      key={idx}
                      style={{
                        background: msg.role === "user" ? "#F5F5F7" : "#FFFFFF",
                        border: "1px solid #E8E8ED",
                        borderRadius: 12,
                        padding: "13px 16px",
                      }}
                    >
                      <div style={{ display: "flex", justifyContent: "space-between", marginBottom: 6 }}>
                        <span style={{ fontSize: 11.5, fontWeight: 600, color: "#86868B", textTransform: "uppercase" }}>
                          {msg.role === "user" ? "You" : "Repository Tutor"}
                        </span>
                        {msg.mode && (
                          <StatusPill
                            label={msg.mode === "openai_grounded" ? "OpenAI Grounded" : "AST Grounded"}
                            tone={msg.mode === "openai_grounded" ? "accent" : "neutral"}
                          />
                        )}
                      </div>

                      <div style={{ fontSize: 13.5, lineHeight: 1.65, whiteSpace: "pre-wrap" }}>
                        <RichInlineText text={msg.content} />
                      </div>

                      {msg.citations && msg.citations.length > 0 && (
                        <div style={{ display: "flex", gap: 6, flexWrap: "wrap", marginTop: 10 }}>
                          {msg.citations.map((cit, cIdx) => (
                            <button
                              key={cIdx}
                              type="button"
                              onClick={() => setSelectedFile(cit.file_path)}
                              className="cf-pill cf-pill-accent mono"
                              style={{ cursor: "pointer", fontSize: 11.5 }}
                            >
                              <FileCode2 size={11} />
                              {cit.file_path}:{cit.line_start}-{cit.line_end}
                            </button>
                          ))}
                        </div>
                      )}

                      {msg.follow_up_questions && msg.follow_up_questions.length > 0 && (
                        <div style={{ display: "flex", gap: 6, flexWrap: "wrap", marginTop: 10 }}>
                          {msg.follow_up_questions.map((fq) => (
                            <button
                              key={fq}
                              type="button"
                              onClick={() => handleAsk(fq)}
                              style={{
                                background: "none",
                                border: "1px solid #D2D2D7",
                                borderRadius: 999,
                                padding: "3px 10px",
                                fontSize: 11.5,
                                color: "#0071E3",
                                cursor: "pointer",
                              }}
                            >
                              {fq}
                            </button>
                          ))}
                        </div>
                      )}
                    </div>
                  ))
                )}
              </div>

              <form
                onSubmit={(e) => {
                  e.preventDefault();
                  handleAsk();
                }}
                style={{ display: "flex", gap: 8, marginTop: 14 }}
              >
                <input
                  type="text"
                  className="cf-input"
                  placeholder={`Ask about ${selectedFile || analysis.repo_name}…`}
                  value={questionInput}
                  onChange={(e) => setQuestionInput(e.target.value)}
                />
                <button type="submit" className="cf-btn-primary cf-btn-sm" disabled={asking}>
                  <Send size={14} />
                  {asking ? "Thinking…" : "Ask"}
                </button>
              </form>
            </div>
          ) : (
            <div>
              <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: 14 }}>
                <div>
                  <h3 style={{ fontSize: 17, fontWeight: 600, margin: 0 }}>
                    Teach Me This Repository
                  </h3>
                  <span style={{ fontSize: 12.5, color: "#6E6E73" }}>
                    {learningPath
                      ? `${learningPath.completed_count}/${learningPath.total_stages} stages completed`
                      : "Loading curriculum…"}
                  </span>
                </div>
                <button type="button" className="cf-btn-primary cf-btn-sm" onClick={onGoToStudio}>
                  Ready for Challenges
                  <ArrowRight size={13} />
                </button>
              </div>

              <div style={{ display: "grid", gap: 12, maxHeight: "58vh", overflowY: "auto", paddingRight: 4 }}>
                {learningPath?.stages.map((st) => {
                  const chosen = selectedAnswers[st.stage];
                  const answeredCorrect = chosen === st.knowledge_check.answer;
                  return (
                    <div
                      key={st.stage}
                      style={{
                        border: st.completed ? "1px solid #C3E6CE" : "1px solid #E8E8ED",
                        background: st.completed ? "#EEF8F1" : "#F5F5F7",
                        borderRadius: 12,
                        padding: "14px 16px",
                      }}
                    >
                      <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: 8 }}>
                        <div style={{ fontSize: 14, fontWeight: 600 }}>
                          {st.stage}. {st.title}
                        </div>
                        <button
                          type="button"
                          className="cf-btn-secondary"
                          style={{ padding: "4px 10px", fontSize: 12 }}
                          onClick={() => toggleStageDone(st.stage)}
                        >
                          <CheckCircle2 size={13} />
                          {st.completed ? "Completed" : "Mark Done"}
                        </button>
                      </div>

                      <p style={{ fontSize: 13, color: "#1D1D1F", margin: "8px 0", lineHeight: 1.55 }}>
                        <RichInlineText text={st.explanation} />
                      </p>

                      {st.relevant_files.length > 0 && (
                        <div style={{ display: "flex", gap: 6, flexWrap: "wrap", marginBottom: 10 }}>
                          {st.relevant_files.map((rf) => (
                            <button
                              key={rf}
                              type="button"
                              onClick={() => setSelectedFile(rf)}
                              className="cf-pill mono"
                              style={{ fontSize: 11, cursor: "pointer" }}
                            >
                              {rf}
                            </button>
                          ))}
                        </div>
                      )}

                      <div style={{ background: "#FFFFFF", borderRadius: 9, padding: "10px 12px", border: "1px solid #E8E8ED" }}>
                        <div style={{ fontSize: 12, fontWeight: 600, marginBottom: 6 }}>
                          Knowledge Check: <RichInlineText text={st.knowledge_check.question} />
                        </div>
                        <div style={{ display: "flex", gap: 6, flexWrap: "wrap" }}>
                          {st.knowledge_check.options.map((opt) => (
                            <button
                              key={opt}
                              type="button"
                              onClick={() => setSelectedAnswers((p) => ({ ...p, [st.stage]: opt }))}
                              className="cf-btn-secondary"
                              style={{
                                padding: "4px 10px",
                                fontSize: 11.5,
                                borderColor: chosen === opt ? "#0071E3" : undefined,
                              }}
                            >
                              {opt}
                            </button>
                          ))}
                        </div>
                        {chosen && (
                          <div style={{ fontSize: 12, marginTop: 6, color: answeredCorrect ? "#1B6E39" : "#B82B25" }}>
                            {answeredCorrect ? "Correct!" : "Review the explanation above and try again."}
                          </div>
                        )}
                      </div>
                    </div>
                  );
                })}
              </div>
            </div>
          )}
        </div>

        {/* RIGHT: Context, Insights & Active File Source */}
        <div style={{ display: "flex", flexDirection: "column", gap: 14 }}>
          <div className="cf-surface-muted" style={{ padding: 16 }}>
            <div style={{ fontSize: 11.5, fontWeight: 600, color: "#86868B", textTransform: "uppercase" }}>
              Repository Context
            </div>
            <div style={{ fontSize: 15, fontWeight: 600, marginTop: 6 }}>{analysis.repo_name}</div>
            <div style={{ display: "flex", gap: 6, flexWrap: "wrap", marginTop: 8 }}>
              <StatusPill label={analysis.primary_language} tone="accent" />
              {analysis.frameworks.map((fw) => (
                <StatusPill key={fw} label={fw} />
              ))}
            </div>
            {analysis.language_support && (
              <div style={{ fontSize: 12, color: "#6E6E73", marginTop: 10 }}>
                Parsers:{" "}
                {Object.entries(analysis.language_support)
                  .map(([k, v]) => `${k} (${v})`)
                  .join(" · ")}
              </div>
            )}
          </div>

          <div className="cf-surface" style={{ overflow: "hidden" }}>
            <div
              style={{
                padding: "10px 14px",
                background: "#F5F5F7",
                borderBottom: "1px solid #E8E8ED",
                display: "flex",
                justifyContent: "space-between",
                alignItems: "center",
              }}
            >
              <span className="mono" style={{ fontSize: 12, fontWeight: 600 }}>
                {selectedFile || "Select a file"}
              </span>
              {activeMod && (
                <span style={{ fontSize: 11.5, color: "#6E6E73" }}>{activeMod.lines} lines</span>
              )}
            </div>
            <pre
              className="cf-code-block"
              style={{
                border: "none",
                borderRadius: 0,
                background: "#FFFFFF",
                maxHeight: "44vh",
                fontSize: 11.5,
                padding: 14,
              }}
            >
              {fileContent
                ? fileContent.content
                    .split("\n")
                    .slice(0, 120)
                    .map((line, i) => `${String(i + 1).padStart(3, " ")} | ${line}`)
                    .join("\n")
                : "Select a repository file on the left to inspect its source."}
            </pre>
          </div>
        </div>
      </div>
    </div>
  );
}
