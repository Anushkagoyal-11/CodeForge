import React, { useCallback, useEffect, useState } from "react";
import { AnimatePresence, MotionConfig, motion } from "motion/react";
import {
  Activity,
  BarChart3,
  BookOpen,
  Code2,
  FolderGit2,
  GitBranch,
  History,
  LayoutGrid,
  Settings,
  ShieldCheck,
  Sparkles,
} from "lucide-react";
import { api } from "./api";
import type {
  Challenge,
  DashboardPayload,
  GeneratedTestSuite,
  MutationReport,
  QualityReport,
  ReferenceSolution,
  RepositoryAnalysis,
  ValidationReport,
} from "./types";
import { ArchitectureView } from "./components/ArchitectureView";
import { BenchmarksView } from "./components/BenchmarksView";
import { CodeForgeMark, StatusPill } from "./components/Common";
import { HistoryView } from "./components/HistoryView";
import { LandingPage } from "./components/LandingPage";
import { OverviewView } from "./components/OverviewView";
import { RepositoriesView } from "./components/RepositoriesView";
import { SettingsView } from "./components/SettingsView";
import { SolutionsView } from "./components/SolutionsView";
import { StudioView } from "./components/StudioView";
import { TutorView } from "./components/TutorView";
import { ValidationView } from "./components/ValidationView";

const APPLE_EASE: [number, number, number, number] = [0.22, 1, 0.36, 1];

type WorkspaceTab =
  | "overview"
  | "repositories"
  | "tutor"
  | "architecture"
  | "studio"
  | "solutions"
  | "validation"
  | "benchmarks"
  | "history"
  | "settings";

const NAV_ITEMS: { id: WorkspaceTab; label: string; icon: React.ComponentType<{ size?: number }> }[] = [
  { id: "overview", label: "Overview", icon: LayoutGrid },
  { id: "repositories", label: "Repositories", icon: FolderGit2 },
  { id: "tutor", label: "Repository Tutor", icon: BookOpen },
  { id: "architecture", label: "Architecture", icon: GitBranch },
  { id: "studio", label: "Challenge Studio", icon: Sparkles },
  { id: "solutions", label: "Solutions", icon: Code2 },
  { id: "validation", label: "Validation", icon: ShieldCheck },
  { id: "benchmarks", label: "Benchmarks", icon: BarChart3 },
  { id: "history", label: "History", icon: History },
  { id: "settings", label: "Settings", icon: Settings },
];

export default function App() {
  const [surface, setSurface] = useState<"landing" | "workspace">("landing");
  const [activeTab, setActiveTab] = useState<WorkspaceTab>("overview");
  const [dashboard, setDashboard] = useState<DashboardPayload | null>(null);

  const [analysis, setAnalysis] = useState<RepositoryAnalysis | null>(null);
  const [challenges, setChallenges] = useState<Challenge[]>([]);
  const [selectedChallengeId, setSelectedChallengeId] = useState<string | null>(null);
  const [solutionMap, setSolutionMap] = useState<Record<string, ReferenceSolution>>({});
  const [testSuiteMap, setTestSuiteMap] = useState<Record<string, GeneratedTestSuite>>({});
  const [validationMap, setValidationMap] = useState<Record<string, ValidationReport>>({});
  const [mutationMap, setMutationMap] = useState<Record<string, MutationReport>>({});
  const [qualityMap, setQualityMap] = useState<Record<string, QualityReport>>({});

  const hydrateRepoChallenges = useCallback(async (repoId: string) => {
    try {
      const res = await api.listChallenges(repoId);
      const repoChallenges = res.items.map((i) => i.challenge);
      const nextQual: Record<string, QualityReport> = {};
      const nextVal: Record<string, ValidationReport> = {};
      const nextMut: Record<string, MutationReport> = {};
      const nextSol: Record<string, ReferenceSolution> = {};
      const nextTests: Record<string, GeneratedTestSuite> = {};

      res.items.forEach((item) => {
        if (item.quality) nextQual[item.challenge.id] = item.quality;
        if (item.validation) nextVal[item.challenge.id] = item.validation;
      });

      // Hydrate solution/tests for the primary challenge if already saved
      if (repoChallenges.length > 0) {
        try {
          const bundle = await api.getChallengeBundle(repoChallenges[0].id);
          if (bundle.solution) nextSol[repoChallenges[0].id] = bundle.solution;
          if (bundle.test_suite) nextTests[repoChallenges[0].id] = bundle.test_suite;
          if (bundle.validation) nextVal[repoChallenges[0].id] = bundle.validation;
          if (bundle.mutation) nextMut[repoChallenges[0].id] = bundle.mutation;
          if (bundle.quality) nextQual[repoChallenges[0].id] = bundle.quality;
        } catch {
          // ignore
        }
      }

      setChallenges(repoChallenges);
      setSelectedChallengeId(repoChallenges[0]?.id ?? null);
      setQualityMap(nextQual);
      setValidationMap(nextVal);
      setMutationMap(nextMut);
      setSolutionMap(nextSol);
      setTestSuiteMap(nextTests);
    } catch {
      setChallenges([]);
      setSelectedChallengeId(null);
    }
  }, []);

  const refreshDashboard = useCallback(async () => {
    try {
      const data = await api.getDashboard();
      setDashboard(data);
      return data;
    } catch {
      return null;
    }
  }, []);

  useEffect(() => {
    refreshDashboard().then((data) => {
      if (data?.latest_analysis) {
        setAnalysis((prev) => {
          if (prev) return prev;
          hydrateRepoChallenges(data.latest_analysis!.repo_id);
          return data.latest_analysis!;
        });
      }
    });
  }, [refreshDashboard, hydrateRepoChallenges]);

  useEffect(() => {
    window.scrollTo({ top: 0, left: 0, behavior: "instant" as ScrollBehavior });
  }, [surface, activeTab]);

  const handleLaunch = (tab: WorkspaceTab = "overview") => {
    window.scrollTo({ top: 0, left: 0, behavior: "instant" as ScrollBehavior });
    setActiveTab(tab);
    setSurface("workspace");
  };

  const handleAnalysisLoaded = async (loaded: RepositoryAnalysis) => {
    setAnalysis(loaded);
    setSolutionMap({});
    setTestSuiteMap({});
    setValidationMap({});
    setMutationMap({});
    setQualityMap({});
    await hydrateRepoChallenges(loaded.repo_id);
    await refreshDashboard();
  };

  const handleSelectChallenge = async (id: string) => {
    setSelectedChallengeId(id);
    if (!solutionMap[id] && !testSuiteMap[id]) {
      try {
        const bundle = await api.getChallengeBundle(id);
        if (bundle.solution) {
          setSolutionMap((prev) => ({ ...prev, [id]: bundle.solution! }));
        }
        if (bundle.test_suite) {
          setTestSuiteMap((prev) => ({ ...prev, [id]: bundle.test_suite! }));
        }
        if (bundle.validation) {
          setValidationMap((prev) => ({ ...prev, [id]: bundle.validation! }));
        }
        if (bundle.mutation) {
          setMutationMap((prev) => ({ ...prev, [id]: bundle.mutation! }));
        }
        if (bundle.quality) {
          setQualityMap((prev) => ({ ...prev, [id]: bundle.quality! }));
        }
      } catch {
        // ignore
      }
    }
  };

  const handleChallengesGenerated = (items: { challenge: Challenge; quality: QualityReport }[]) => {
    const list = items.map((i) => i.challenge);
    const nextQuality = { ...qualityMap };
    items.forEach((i) => {
      nextQuality[i.challenge.id] = i.quality;
    });
    setChallenges(list);
    setQualityMap(nextQuality);
    if (list.length > 0) setSelectedChallengeId(list[0].id);
    refreshDashboard();
  };

  const handleLoadChallengeBundle = async (challengeId: string) => {
    const bundle = await api.getChallengeBundle(challengeId);
    if (bundle.analysis) setAnalysis(bundle.analysis);
    const repoChallenges = await api.listChallenges(bundle.challenge.repo_id);
    const loadedChallenges = repoChallenges.items.map((i) => i.challenge);
    setChallenges(loadedChallenges.length ? loadedChallenges : [bundle.challenge]);
    setSelectedChallengeId(bundle.challenge.id);
    if (bundle.solution) {
      setSolutionMap((prev) => ({ ...prev, [bundle.challenge.id]: bundle.solution! }));
    }
    if (bundle.test_suite) {
      setTestSuiteMap((prev) => ({ ...prev, [bundle.challenge.id]: bundle.test_suite! }));
    }
    if (bundle.validation) {
      setValidationMap((prev) => ({ ...prev, [bundle.challenge.id]: bundle.validation! }));
    }
    if (bundle.mutation) {
      setMutationMap((prev) => ({ ...prev, [bundle.challenge.id]: bundle.mutation! }));
    }
    if (bundle.quality) {
      setQualityMap((prev) => ({ ...prev, [bundle.challenge.id]: bundle.quality! }));
    }
    setActiveTab("studio");
    setSurface("workspace");
  };

  const activeChallengeId = selectedChallengeId ?? challenges[0]?.id ?? null;

  return (
    <MotionConfig reducedMotion="user">
      <AnimatePresence
        mode="wait"
        onExitComplete={() => {
          window.scrollTo({ top: 0, left: 0, behavior: "instant" as ScrollBehavior });
        }}
      >
        {surface === "landing" ? (
          <motion.div
            key="landing"
            initial={{ opacity: 0 }}
            animate={{ opacity: 1 }}
            exit={{ opacity: 0 }}
            transition={{ duration: 0.25, ease: APPLE_EASE }}
          >
            <LandingPage dashboard={dashboard} onLaunch={handleLaunch} />
          </motion.div>
        ) : (
          <motion.div
            key="workspace"
            initial={{ opacity: 0 }}
            animate={{ opacity: 1 }}
            exit={{ opacity: 0 }}
            transition={{ duration: 0.25, ease: APPLE_EASE }}
            className="cf-app-shell"
          >
            {/* Minimal Apple-inspired Workspace Sidebar */}
            <aside className="cf-sidebar">
              <div>
                <button
                  type="button"
                  className="cf-wordmark"
                  style={{ paddingLeft: 6 }}
                  onClick={() => setSurface("landing")}
                  title="Return to CodeForge overview"
                >
                  <CodeForgeMark size={19} />
                  <span>CodeForge</span>
                </button>

                <nav className="cf-side-nav" aria-label="Workspace Navigation">
                  {NAV_ITEMS.map((item) => {
                    const active = activeTab === item.id;
                    const Icon = item.icon;
                    return (
                      <button
                        key={item.id}
                        type="button"
                        className={`cf-side-item ${active ? "cf-side-item-active" : ""}`}
                        onClick={() => setActiveTab(item.id)}
                      >
                        <Icon size={16} />
                        <span>{item.label}</span>
                      </button>
                    );
                  })}
                </nav>
              </div>

              <div
                style={{
                  borderTop: "1px solid #E8E8ED",
                  paddingTop: 14,
                  display: "flex",
                  flexDirection: "column",
                  gap: 8,
                }}
              >
                {analysis && (
                  <div style={{ fontSize: 12, color: "#6E6E73", padding: "0 4px" }}>
                    <div style={{ fontWeight: 600, color: "#1D1D1F" }}>{analysis.repo_name}</div>
                    <div>
                      {analysis.primary_language} · {analysis.total_files} files
                    </div>
                  </div>
                )}

                <div style={{ display: "flex", flexDirection: "column", gap: 6 }}>
                  <StatusPill
                    label={
                      dashboard?.runtime.openai_configured
                        ? "OpenAI Configured"
                        : "Deterministic Fallback"
                    }
                    tone={dashboard?.runtime.openai_configured ? "accent" : "warning"}
                  />
                  <StatusPill
                    label={
                      dashboard?.runtime.docker_available
                        ? "Docker Sandbox"
                        : "Sandbox Unavailable"
                    }
                    tone={dashboard?.runtime.docker_available ? "success" : "warning"}
                  />
                </div>

                <button
                  type="button"
                  className="cf-link-btn"
                  style={{ fontSize: 12.5, paddingLeft: 4, marginTop: 4 }}
                  onClick={() => setSurface("landing")}
                >
                  <Activity size={13} />
                  Product Overview
                </button>
              </div>
            </aside>

            {/* Main Content */}
            <main className="cf-workspace-main">
              <AnimatePresence
        mode="wait"
        onExitComplete={() => {
          window.scrollTo({ top: 0, left: 0, behavior: "instant" as ScrollBehavior });
        }}
      >
                <motion.div
                  key={activeTab}
                  initial={{ opacity: 0, y: 8 }}
                  animate={{ opacity: 1, y: 0 }}
                  exit={{ opacity: 0, y: -6 }}
                  transition={{ duration: 0.22, ease: APPLE_EASE }}
                >
                  {activeTab === "overview" && (
                    <OverviewView
                      dashboard={dashboard}
                      activeAnalysis={analysis}
                      activeChallenges={challenges}
                      activeSolution={
                        activeChallengeId ? solutionMap[activeChallengeId] ?? null : null
                      }
                      activeTestSuite={
                        activeChallengeId ? testSuiteMap[activeChallengeId] ?? null : null
                      }
                      activeValidation={
                        activeChallengeId ? validationMap[activeChallengeId] ?? null : null
                      }
                      onNavigate={(tab) => setActiveTab(tab)}
                      onSelectChallengeId={(id) => {
                        handleLoadChallengeBundle(id);
                      }}
                    />
                  )}

                  {activeTab === "repositories" && (
                    <RepositoriesView
                      analysis={analysis}
                      repositories={dashboard?.repositories ?? []}
                      onAnalysisLoaded={handleAnalysisLoaded}
                      onGoToStudio={() => setActiveTab("studio")}
                    />
                  )}

                  {activeTab === "tutor" && (
                    <TutorView
                      analysis={analysis}
                      onGoToRepositories={() => setActiveTab("repositories")}
                      onGoToStudio={() => setActiveTab("studio")}
                    />
                  )}

                  {activeTab === "architecture" && (
                    <ArchitectureView
                      analysis={analysis}
                      onGoToRepositories={() => setActiveTab("repositories")}
                    />
                  )}

                  {activeTab === "studio" && (
                    <StudioView
                      analysis={analysis}
                      runtime={dashboard?.runtime ?? null}
                      challenges={challenges}
                      selectedChallengeId={activeChallengeId}
                      qualityMap={qualityMap}
                      onChallengesGenerated={handleChallengesGenerated}
                      onSelectChallenge={handleSelectChallenge}
                      onGoToRepositories={() => setActiveTab("repositories")}
                      onGoToSolutions={() => setActiveTab("solutions")}
                      onGoToValidation={() => setActiveTab("validation")}
                    />
                  )}

                  {activeTab === "solutions" && (
                    <SolutionsView
                      analysis={analysis}
                      challenges={challenges}
                      selectedChallengeId={activeChallengeId}
                      solutionMap={solutionMap}
                      onSelectChallenge={handleSelectChallenge}
                      onSolutionGenerated={(cid, sol, qual) => {
                        setSolutionMap((prev) => ({ ...prev, [cid]: sol }));
                        setQualityMap((prev) => ({ ...prev, [cid]: qual }));
                        refreshDashboard();
                      }}
                      onGoToStudio={() => setActiveTab("studio")}
                      onGoToValidation={() => setActiveTab("validation")}
                    />
                  )}

                  {activeTab === "validation" && (
                    <ValidationView
                      analysis={analysis}
                      runtime={dashboard?.runtime ?? null}
                      challenges={challenges}
                      selectedChallengeId={activeChallengeId}
                      solutionMap={solutionMap}
                      testSuiteMap={testSuiteMap}
                      validationMap={validationMap}
                      mutationMap={mutationMap}
                      qualityMap={qualityMap}
                      onSelectChallenge={handleSelectChallenge}
                      onTestsGenerated={(cid, suite, qual) => {
                        setTestSuiteMap((prev) => ({ ...prev, [cid]: suite }));
                        setQualityMap((prev) => ({ ...prev, [cid]: qual }));
                        refreshDashboard();
                      }}
                      onValidated={(cid, rep, qual) => {
                        setValidationMap((prev) => ({ ...prev, [cid]: rep }));
                        setQualityMap((prev) => ({ ...prev, [cid]: qual }));
                        refreshDashboard();
                      }}
                      onMutated={(cid, mut) => {
                        setMutationMap((prev) => ({ ...prev, [cid]: mut }));
                      }}
                      onGoToStudio={() => setActiveTab("studio")}
                    />
                  )}

                  {activeTab === "benchmarks" && (
                    <BenchmarksView
                      analysis={analysis}
                      initialBenchmark={dashboard?.latest_benchmark ?? null}
                      onGoToRepositories={() => setActiveTab("repositories")}
                    />
                  )}

                  {activeTab === "history" && (
                    <HistoryView onLoadChallengeBundle={handleLoadChallengeBundle} />
                  )}

                  {activeTab === "settings" && <SettingsView />}
                </motion.div>
              </AnimatePresence>
            </main>
          </motion.div>
        )}
      </AnimatePresence>
    </MotionConfig>
  );
}
