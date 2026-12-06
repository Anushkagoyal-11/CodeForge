# CodeForge Architecture

CodeForge v2.0 is an AI-Powered Software Repository Intelligence Platform that unifies repository understanding, architecture graphing, guided learning, and verified feature-challenge engineering on a single intelligence layer.

## End-to-End Platform Workflow

`CONNECT REPOSITORY → ANALYZE → UNDERSTAND → EXPLORE → GENERATE → SOLVE → TEST → VALIDATE → EVALUATE`

## Layered System Layout

- **`analyzers/`**: Language-specific AST parsers emitting unified `LanguageAnalysisResult` IR (`SymbolNode`, `RelationshipEdge`).
  - `analyzers/python/python_analyzer.py`: Built-in Python `ast` extractor.
  - `analyzers/typescript/ts_analyzer.py` + `ts_ast.mjs`: Node/TypeScript Compiler API extractor.
  - `analyzers/cpp/cpp_analyzer.py`: Clang AST JSON extractor (`clang -Xclang -ast-dump=json -fsyntax-only`).
- **`services/knowledge_graph/graph.py`**: Directed repository Knowledge Graph storing `nodes` and `edges` with explicit `confidence` (`verified` vs `inferred`).
- **`services/retrieval/retriever.py`**: Layered `CodeRetriever` combining symbol matching, graph neighbor expansion, optional cached embeddings (`embedding_cache` SQLite table), strict context budgeting, and secret redaction.
- **`services/repository_tutor/`**:
  - `tutor.py`: Grounded `RepositoryTutor` producing `TutorResponse` with `verified_facts`, `inferences`, `citations`, and `follow_up_questions`.
  - `learning_path.py`: 10-stage "Teach Me This Repository" guided curriculum anchored to actual repository modules and symbols.
- **`core/`**: Repository ingestion (`repository_manager.py`), analysis orchestration (`analyzer.py`), challenge generation (`challenge_generator.py`), reference solution synthesis (`solution_generator.py`), independent test generation (`test_generator.py`), strict sandbox validation (`validator.py`), 8-dimension scoring (`quality_evaluator.py`), and repeatable benchmarking (`benchmark.py`).
- **`services/challenge_generation/verifier.py`**: Pre-acceptance verification gates and `build_requirement_traceability`.
- **`evaluation/mutation/mutator.py`**: AST mutation engine (`MutationTester`) verifying test suite fault detection sensitivity.
- **`infrastructure/sandbox/docker_runner.py`**: Hardened Docker sandbox runner (`--network=none`, `--read-only`, `--cap-drop=ALL`, non-root user).
- **`database/db.py`**: SQLite persistence (`DatabaseManager`) with schema migrations for `commit_hash`, `embedding_cache`, `tutor_messages`, `learning_progress`, and `mutations`.
- **`api/server.py` & `frontend/`**: FastAPI REST service + Apple-inspired React/Motion workspace with 10 focused views.
