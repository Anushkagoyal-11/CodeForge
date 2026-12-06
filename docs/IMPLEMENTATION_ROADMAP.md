# CodeForge Implementation Roadmap

Prioritized by engineering impact, risk reduction, and architectural dependencies.

---

## Phase 1 — Foundation: Multi-Language Analyzers & Knowledge Graph (High Impact, Low Risk)
1. Create `analyzers/base.py` defining `BaseAnalyzer` and the unified IR (`SymbolNode`, `RelationshipEdge`, `LanguageAnalysisResult`).
2. Implement `analyzers/python/python_analyzer.py` extracting AST symbols, calls, decorators, complexity, inheritance, and test coverage hints.
3. Implement `analyzers/typescript/ts_analyzer.py` backed by the TypeScript Compiler API (`node` + `typescript`) for `.js`/`.jsx`/`.ts`/`.tsx`.
4. Implement `analyzers/cpp/cpp_analyzer.py` backed by Clang AST (`clang -Xclang -ast-dump=json`) with explicit partial-support reporting when headers/clang fail.
5. Build `services/knowledge_graph/graph.py` with SQLite/JSON persistence and query APIs (`find_related_files`, `find_callers`, `trace_execution_flows`, `find_impacted_components`, `find_tests_for_symbol`, `explore_class_hierarchy`).

## Phase 2 — Intelligence Layer: Layered RAG, Repository Tutor & Learning Paths (High Impact, Medium Complexity)
1. Implement `services/retrieval/retriever.py` combining path, symbol, AST metadata, graph neighbors, keyword scoring, optional cached embeddings, context-window budgeting, and secret redaction.
2. Implement `services/repository_tutor/tutor.py` grounded strictly in retrieved snippets and verified graph facts with clickable file/line references and persisted conversation history.
3. Implement `services/repository_tutor/learning_path.py` for **Teach Me This Repository** (10-stage repo-specific curriculum + knowledge checks).

## Phase 3 — Security & Verification: Hardened Sandbox, Quality Gates & Mutation Testing (Critical Risk Reduction)
1. Harden Docker execution in `infrastructure/sandbox/docker_runner.py` (non-root user, `--network=none`, `--read-only`, `--cap-drop=ALL`, `--pids-limit`, CPU/RAM/timeout, zero host secret mounts).
2. Enforce strict non-fallback behavior in `core/validator.py`: report `VALIDATION UNAVAILABLE — SANDBOX NOT AVAILABLE` when Docker is absent.
3. Implement `services/challenge_generation/verifier.py` (10 pre-acceptance quality gates + requirement-to-test traceability).
4. Implement `evaluation/mutation/mutator.py` (AST-based mutation engine reporting killed/survived mutants and mutation score).
5. Upgrade `core/quality_evaluator.py` (8 documented dimensions) and `core/benchmark.py` (commit, seed, latency, mutation score, artifact hashes, accepted/rejected rates).

## Phase 4 — API, Database & Apple-Inspired Frontend Expansion (High User Impact)
1. Upgrade `database/db.py` with schema migrations, commit hashes, tutor threads, learning progress, graph snapshots, embedding cache, and artifact retention cleanup.
2. Upgrade `api/server.py` with request IDs, centralized error handlers, streaming upload limits, paginated history, and Tutor / Graph / Learn / Mutation / Settings endpoints.
3. Expand React UI (`frontend/src/`) to the 10-view navigation (`Overview`, `Repositories`, `Repository Tutor`, `Architecture Explorer`, `Challenge Studio`, `Solutions`, `Validation`, `Benchmarks`, `History`, `Settings`).

## Phase 5 — Verification, CI & Complete Documentation
1. Expand unit, integration, API, security, and E2E tests in `tests/` plus frontend component tests in `frontend/`.
2. Add `.github/workflows/ci.yml` covering Ruff, type checks, pytest, TypeScript check, frontend tests, and production Vite build.
3. Write `docs/ARCHITECTURE.md`, `docs/REPOSITORY_ANALYSIS.md`, `docs/AI_RETRIEVAL.md`, `docs/SECURITY.md`, `docs/TESTING.md`, `docs/DEVELOPMENT_GUIDE.md`, and update `README.md`.
