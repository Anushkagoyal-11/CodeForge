export interface RuntimeHealth {
  status: string;
  openai_configured: boolean;
  openai_model: string;
  docker_available: boolean;
  execution_mode: string;
  sandbox_label: string;
}

export interface DashboardStats {
  repositories_analyzed: number;
  challenges_generated: number;
  validated_solutions: number;
  test_pass_rate: number;
  total_tests_executed: number;
  total_tests_passed: number;
}

export interface RepositorySummary {
  repo_id: string;
  name: string;
  source_type: string;
  source_value: string;
  primary_language: string;
  total_files: number;
  total_lines: number;
  created_at: string;
}

export interface FunctionInfo {
  name: string;
  args: string[];
  return_annotation?: string | null;
  docstring?: string | null;
  complexity: number;
  line_start: number;
  line_end: number;
}

export interface ClassInfo {
  name: string;
  bases: string[];
  docstring?: string | null;
  methods: FunctionInfo[];
}

export interface ModuleInfo {
  path: string;
  lines: number;
  docstring?: string | null;
  imports: string[];
  classes: ClassInfo[];
  functions: FunctionInfo[];
  is_test: boolean;
  todos: string[];
  parse_error?: string | null;
}

export interface RepositoryAnalysis {
  repo_id: string;
  repo_name: string;
  root_path: string;
  primary_language: string;
  languages: Record<string, number>;
  frameworks: string[];
  dependencies: string[];
  directory_tree: string;
  total_files: number;
  total_lines: number;
  important_files: string[];
  test_files: string[];
  modules: ModuleInfo[];
  existing_features: string[];
  feature_opportunities: { area: string; target: string; description: string }[];
  warnings: string[];
}

export interface Challenge {
  id: string;
  repo_id: string;
  title: string;
  problem_description: string;
  business_context: string;
  technical_requirements: string[];
  acceptance_criteria: string[];
  expected_behavior: string;
  edge_cases: string[];
  difficulty_level: "Beginner" | "Intermediate" | "Advanced" | string;
  estimated_completion_time: string;
  relevant_files: string[];
  generation_mode: "llm" | "fallback" | string;
  seed?: number | null;
  archetype: string;
  target_module: string;
  target_symbol: string;
  created_at: string;
}

export interface QualityDimension {
  score: number;
  max: number;
}

export interface QualityReport {
  challenge_id: string;
  total_score: number;
  grade: string;
  breakdown: Record<string, QualityDimension>;
  notes: string[];
  evaluation_principle: string;
}

export interface FileChange {
  path: string;
  action: string;
  content: string;
  original_content: string;
  diff: string;
}

export interface ReferenceSolution {
  challenge_id: string;
  explanation: string;
  file_changes: FileChange[];
  generation_mode: string;
  created_at: string;
}

export interface GeneratedTestSuite {
  challenge_id: string;
  test_file_path: string;
  test_code: string;
  categories_covered: string[];
  test_count: number;
  generation_mode: string;
  created_at: string;
}

export interface TestCaseResult {
  name: string;
  classname: string;
  status: string;
  duration_seconds: number;
  message: string;
}

export interface ValidationReport {
  challenge_id: string;
  total_tests: number;
  passed_tests: number;
  failed_tests: number;
  skipped_tests: number;
  error_tests: number;
  existing_tests_total: number;
  existing_tests_passed: number;
  existing_tests_failed: number;
  existing_tests_status: string;
  execution_status: string;
  overall_status: string;
  execution_mode: string;
  sandbox_label: string;
  duration_seconds: number;
  pass_rate: number;
  error_messages: string[];
  raw_output: string;
  existing_tests_output: string;
  test_cases: TestCaseResult[];
  created_at: string;
}

export interface BenchmarkItemRecord {
  challenge_id: string;
  title: string;
  difficulty: string;
  archetype: string;
  target_module: string;
  generation_mode: string;
  solution_generated: boolean;
  tests_generated: boolean;
  total_tests: number;
  passed_tests: number;
  failed_tests: number;
  validation_status: string;
  quality_score: number;
  duration_seconds: number;
}

export interface BenchmarkReport {
  benchmark_id: string;
  repo_id: string;
  repo_name: string;
  seed: number;
  mode: string;
  requested_count: number;
  generated_count: number;
  similarity_threshold: number;
  diversity_score: number;
  avg_pairwise_similarity: number;
  duplicate_pairs: {
    challenge_a: string;
    title_a: string;
    challenge_b: string;
    title_b: string;
    similarity: number;
  }[];
  unique_count: number;
  repeatability_verified: boolean;
  repeatability_match_rate: number;
  solution_success_rate: number;
  validation_pass_rate: number;
  test_pass_rate: number;
  avg_quality_score: number;
  difficulty_distribution: Record<string, number>;
  file_coverage_ratio: number;
  total_duration_seconds: number;
  items: BenchmarkItemRecord[];
  pairwise_matrix: number[][];
  created_at: string;
}

export interface DashboardPayload {
  stats: DashboardStats;
  repositories: RepositorySummary[];
  latest_analysis?: RepositoryAnalysis | null;
  latest_bundle?: {
    solution: ReferenceSolution | null;
    test_suite: GeneratedTestSuite | null;
  };
  recent_challenges: {
    challenge: Challenge;
    quality: QualityReport | null;
    validation: ValidationReport | null;
  }[];
  latest_validations: {
    challenge_title: string;
    report: ValidationReport;
  }[];
  latest_benchmark: BenchmarkReport | null;
  runtime: RuntimeHealth;
}
