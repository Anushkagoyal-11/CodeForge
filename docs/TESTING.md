# Testing & Verification Strategy

## Test Suites

- **Repository Ingestion & AST Analysis** (`tests/test_analyzer.py`, `tests/test_analyzers_graph.py`): Verifies Python AST, TypeScript Compiler API (`ts_ast.mjs`), C++ Clang AST, ZIP path safety, and `KnowledgeGraph` queries.
- **Layered Retrieval & Tutor** (`tests/test_retrieval_tutor.py`): Verifies `CodeRetriever` ranking, `.env` exclusion, inline secret scrubbing, SQLite `embedding_cache` roundtrips, `RepositoryTutor` citations, and the 10-stage learning path.
- **Generation & Determinism** (`tests/test_generator.py`): Verifies challenge synthesis, fixed-seed repeatability, and safe relative paths.
- **Validation, Mutation & Security** (`tests/test_validator.py`, `tests/test_security_mutation.py`): Verifies Docker command hardening flags, strict `UNAVAILABLE` behavior when Docker is missing, controlled local pytest validation (`allow_unsafe_local_for_tests=True`), AST `MutationTester` fault injection, `ChallengeVerificationGate`, requirement traceability, and FastAPI security/pagination endpoints.
- **Sample Project Baseline** (`sample_repo/tests/test_taskflow.py`): Baseline regression suite for the bundled `taskflow` repository.
- **Frontend Smoke Tests** (`frontend/src/__tests__/smoke.test.mjs`): Verifies all 10 workspace views, design-system color constraints, and grounding indicators via `node --test`.

## Running Tests Locally

```bash
# Python tests
.venv/bin/python -m pytest -v tests/ sample_repo/tests/

# Frontend typecheck + build + smoke tests
cd frontend && npm run build
node --test src/__tests__/smoke.test.mjs
```
