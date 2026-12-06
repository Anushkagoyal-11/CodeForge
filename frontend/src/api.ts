import type {
  BenchmarkReport,
  Challenge,
  DashboardPayload,
  GeneratedTestSuite,
  QualityReport,
  ReferenceSolution,
  RepositoryAnalysis,
  RepositorySummary,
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

  listChallenges: (repoId?: string) =>
    requestJson<{
      items: {
        repo_name: string;
        challenge: Challenge;
        quality: QualityReport | null;
        validation: ValidationReport | null;
        has_solution: boolean;
        has_tests: boolean;
      }[];
    }>(repoId ? `/api/challenges?repo_id=${encodeURIComponent(repoId)}` : "/api/challenges"),

  getChallengeBundle: (challengeId: string) =>
    requestJson<{
      challenge: Challenge;
      analysis: RepositoryAnalysis | null;
      solution: ReferenceSolution | null;
      test_suite: GeneratedTestSuite | null;
      validation: ValidationReport | null;
      quality: QualityReport | null;
    }>(`/api/challenges/${encodeURIComponent(challengeId)}`),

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
