import type {
  BenchmarkReport,
  Challenge,
  DashboardPayload,
  GeneratedTestSuite,
  LearningPathPayload,
  MutationReport,
  QualityReport,
  ReferenceSolution,
  RepositoryAnalysis,
  RepositorySummary,
  TutorResponsePayload,
  ValidationReport,
} from "./types";

async function requestJson<T>(url: string, options?: RequestInit): Promise<T> {
  const res = await fetch(url, options);
  const text = await res.text();
  let data: Record<string, unknown> = {};
  if (text) {
    try {
      data = JSON.parse(text);
    } catch {
      throw new Error(text);
    }
  }
  if (!res.ok) {
    const detail = typeof data.detail === "string" ? data.detail : `Request failed (${res.status})`;
    throw new Error(detail);
  }
  return data as T;
}

export const api = {
  getDashboard: () => requestJson<DashboardPayload>("/api/dashboard"),

  listRepositories: () => requestJson<RepositorySummary[]>("/api/repositories"),

  getRepository: (repoId: string) =>
    requestJson<{ analysis: RepositoryAnalysis }>(`/api/repositories/${encodeURIComponent(repoId)}`),

  ingestSample: () =>
    requestJson<{ analysis: RepositoryAnalysis }>("/api/repositories/sample", { method: "POST" }),

  ingestGitHub: (url: string) =>
    requestJson<{ analysis: RepositoryAnalysis }>("/api/repositories/github", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ url }),
    }),

  ingestZip: (file: File) => {
    const form = new FormData();
    form.append("file", file);
    return requestJson<{ analysis: RepositoryAnalysis }>("/api/repositories/zip", {
      method: "POST",
      body: form,
    });
  },

  generateChallenges: (repoId: string, count: number, seed: number, mode: string) =>
    requestJson<{ challenges: { challenge: Challenge; quality: QualityReport }[] }>(
      "/api/challenges/generate",
      {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ repo_id: repoId, count, seed, mode }),
      }
    ),

  listChallenges: (repoId?: string, page = 1, pageSize = 50) => {
    const params = new URLSearchParams({
      page: String(page),
      page_size: String(pageSize),
    });
    if (repoId) params.set("repo_id", repoId);
    return requestJson<{
      total: number;
      page: number;
      page_size: number;
      items: {
        repo_name: string;
        challenge: Challenge;
        quality: QualityReport | null;
        validation: ValidationReport | null;
        has_solution: boolean;
        has_tests: boolean;
      }[];
    }>(`/api/challenges?${params.toString()}`);
  },

  getChallengeBundle: (challengeId: string) =>
    requestJson<{
      challenge: Challenge;
      analysis: RepositoryAnalysis | null;
      solution: ReferenceSolution | null;
      test_suite: GeneratedTestSuite | null;
      validation: ValidationReport | null;
      mutation?: MutationReport | null;
      quality: QualityReport | null;
    }>(`/api/challenges/${encodeURIComponent(challengeId)}`),

  mutateChallenge: (challengeId: string) =>
    requestJson<{ mutation: MutationReport }>(
      `/api/challenges/${encodeURIComponent(challengeId)}/mutate`,
      { method: "POST" }
    ),

  getRepositoryFile: (repoId: string, path: string) =>
    requestJson<{ path: string; content: string; lines: number }>(
      `/api/repositories/${encodeURIComponent(repoId)}/file?path=${encodeURIComponent(path)}`
    ),

  getRepositoryGraph: (repoId: string, symbol?: string, file?: string) => {
    const params = new URLSearchParams();
    if (symbol) params.set("symbol", symbol);
    if (file) params.set("file", file);
    const qs = params.toString();
    return requestJson<{
      graph: NonNullable<RepositoryAnalysis["knowledge_graph"]>;
      hierarchies: { subclass: string; file_path: string; base: string; confidence: string }[];
      impact?: {
        target: string;
        direct_callers: { caller_name: string; file_path: string; line: number; confidence: string }[];
        affected_files: string[];
        associated_tests: { test_name: string; file_path: string; line: number }[];
      };
      flows?: { symbol: string; confidence: string; line?: number }[][];
    }>(`/api/repositories/${encodeURIComponent(repoId)}/graph${qs ? `?${qs}` : ""}`);
  },

  getTutorHistory: (repoId: string) =>
    requestJson<{
      messages: {
        id: number;
        role: "user" | "assistant";
        content: string;
        metadata?: {
          citations?: TutorResponsePayload["citations"];
          verified_facts?: string[];
          inferences?: string[];
          follow_up_questions?: string[];
          mode?: string;
        };
        created_at: string;
      }[];
    }>(`/api/repositories/${encodeURIComponent(repoId)}/tutor`),

  askTutor: (repoId: string, question: string, focusFile?: string, mode = "auto") =>
    requestJson<{ response: TutorResponsePayload }>(
      `/api/repositories/${encodeURIComponent(repoId)}/tutor`,
      {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ question, focus_file: focusFile ?? null, mode }),
      }
    ),

  getLearningPath: (repoId: string) =>
    requestJson<{ learning_path: LearningPathPayload }>(
      `/api/repositories/${encodeURIComponent(repoId)}/learn`
    ),

  saveLearningProgress: (repoId: string, completedStages: number[]) =>
    requestJson<{ learning_path: LearningPathPayload }>(
      `/api/repositories/${encodeURIComponent(repoId)}/learn/progress`,
      {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ completed_stages: completedStages }),
      }
    ),

  getSettings: () =>
    requestJson<{
      runtime: DashboardPayload["runtime"];
      limits: Record<string, unknown>;
    }>("/api/settings"),

  cleanupArtifacts: (keepLatest = 8) =>
    requestJson<{ kept_repos: number; removed_snapshot_dirs: number }>(
      `/api/settings/cleanup?keep_latest_repos=${keepLatest}`,
      { method: "POST" }
    ),

  generateSolution: (challengeId: string, mode: string) =>
    requestJson<{ solution: ReferenceSolution; quality: QualityReport }>(
      `/api/challenges/${encodeURIComponent(challengeId)}/solution`,
      {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ mode }),
      }
    ),

  generateTests: (challengeId: string, mode: string) =>
    requestJson<{ test_suite: GeneratedTestSuite; quality: QualityReport }>(
      `/api/challenges/${encodeURIComponent(challengeId)}/tests`,
      {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ mode }),
      }
    ),

  validateChallenge: (challengeId: string) =>
    requestJson<{ validation: ValidationReport; quality: QualityReport }>(
      `/api/challenges/${encodeURIComponent(challengeId)}/validate`,
      { method: "POST" }
    ),

  runBenchmark: (params: {
    repo_id: string;
    count: number;
    seed: number;
    mode: string;
    similarity_threshold: number;
    execute_validation: boolean;
    check_repeatability: boolean;
  }) =>
    requestJson<{ benchmark: BenchmarkReport }>("/api/benchmarks/run", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(params),
    }),

  listBenchmarks: () => requestJson<{ benchmarks: BenchmarkReport[] }>("/api/benchmarks"),
};
