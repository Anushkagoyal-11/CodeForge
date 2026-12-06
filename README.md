# CodeForge — AI-Powered Software Repository Intelligence Platform

> **Connect any repository. Understand its architecture. Build & verify engineering challenges.**

CodeForge v2.0 evolves CodeForge into an **AI-Powered Software Repository Intelligence Platform** with a unified intelligence layer powering repository understanding, interactive Q&A, guided onboarding, and verified coding-challenge generation:

```text
CONNECT REPOSITORY → ANALYZE → UNDERSTAND → EXPLORE → GENERATE → SOLVE → TEST → VALIDATE → EVALUATE
```

---

## Core Capabilities

- **Multi-Language Repository Analysis (`analyzers/`, `core/analyzer.py`)**
  - **Python** (`full`): built-in `ast` parser extracting classes, methods, functions, decorators, inheritance, calls, imports, and test links.
  - **TypeScript / JavaScript** (`full`/`partial`): real TypeScript Compiler API (`analyzers/typescript/ts_ast.mjs`) for `.ts`, `.tsx`, `.js`, `.jsx`, `.mjs`, `.cjs`.
  - **C++** (`full`/`partial`): Clang AST JSON extraction (`clang -Xclang -ast-dump=json -fsyntax-only`) + `#include` dependency extraction.
  - Captures `commit_hash` on GitHub clones and reports explicit per-language support status (`full` / `partial`).
- **Repository Knowledge Graph (`services/knowledge_graph/graph.py`)**
  - Builds a directed graph of modules, classes, functions, imports, calls, inheritance, and test links with explicit `verified` vs `inferred` confidence levels.
  - Query APIs: callers, dependencies, execution flows, impacted components, associated tests, and class hierarchies.
- **Layered Code Retrieval & Grounded AI Tutor (`services/retrieval/`, `services/repository_tutor/`)**
  - Combines exact symbol/file matching, graph neighbor expansion, SQLite-cached embeddings (`embedding_cache`), strict context budgets, and secret redaction.
  - Includes a **Repository Tutor** with clickable file:line citations and a 10-stage **"Teach Me This Repository"** onboarding path with SQLite progress tracking.
- **Verified Challenge Generation & Traceability (`core/challenge_generator.py`, `services/challenge_generation/verifier.py`)**
  - Pre-acceptance verification gates check schema completeness, repository file/symbol grounding, non-bug-fix scope, ambiguity, and duplicate similarity before challenges are accepted.
  - Maps technical requirements and acceptance criteria to generated test functions (`requirement_traceability`).
- **Strict Non-Fallback Sandbox Validation & AST Mutation Testing (`core/validator.py`, `infrastructure/sandbox/`, `evaluation/mutation/`)**
  - Hardened Docker execution (`--network=none`, `--read-only`, `--cap-drop=ALL`, `--security-opt=no-new-privileges`, `--pids-limit=64`, `--memory=512m`, `--cpus=1`, non-root `65534:65534`).
  - **Zero unsandboxed fallback**: when Docker is unavailable, validation and mutation testing stop safely and report `VALIDATION UNAVAILABLE — SANDBOX NOT AVAILABLE`.
- **8-Dimension Quality Evaluation & Repeatability Benchmarks (`core/quality_evaluator.py`, `core/benchmark.py`)**
  - Scores 0–100 across Completeness, Grounding, Solution Quality, Behavioral Test Depth, Mutation Score, Edge-Case Depth, Code Readability, and Anti-Gaming Resilience — each with clear human-readable explanations.
- **Apple-Inspired 10-View Workspace (`frontend/`)**
  - Overview · Repositories · Repository Tutor · Architecture · Challenge Studio · Solutions · Validation · Benchmarks · History · Settings.

---

## Documentation

- [Engineering Audit](docs/ENGINEERING_AUDIT.md)
- [Implementation Roadmap](docs/IMPLEMENTATION_ROADMAP.md)
- [Architecture](docs/ARCHITECTURE.md)
- [Repository Analysis & Knowledge Graph](docs/REPOSITORY_ANALYSIS.md)
- [AI Retrieval, Tutor & Learning Path](docs/AI_RETRIEVAL.md)
- [Security Controls](docs/SECURITY.md)
- [Testing Strategy](docs/TESTING.md)
- [Development Guide](docs/DEVELOPMENT_GUIDE.md)

---

## Setup & Running CodeForge

1. **Python environment**
   ```bash
   python3 -m venv .venv
   source .venv/bin/activate
   pip install -r requirements.txt
   ```
2. **Build frontend (optional if already built in `frontend/dist/`)**
   ```bash
   cd frontend && npm install && npm run build && cd ..
   ```
3. **Start FastAPI + React web app**
   ```bash
   .venv/bin/python -m uvicorn api.server:app --host 127.0.0.1 --port 8000
   ```
   Open `http://127.0.0.1:8000` in your browser.

---

## Automated Verification

```bash
# Python backend, analyzer, graph, retrieval, security, and API tests
.venv/bin/python -m pytest -v tests/ sample_repo/tests/

# Frontend typecheck + production bundle + smoke tests
cd frontend && npm run build
node --test src/__tests__/smoke.test.mjs
```
