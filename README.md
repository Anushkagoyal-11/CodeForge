# CodeForge — AI-Powered Coding Challenge Factory

> **Turn Existing Codebases Into Validated Coding Challenges.**

CodeForge is an end-to-end automated engineering pipeline that ingests an existing software repository (via ZIP upload, public GitHub URL, or local sample project), analyzes its architecture using Python AST, synthesizes realistic codebase-grounded coding challenges, generates reference implementations and independent Pytest suites, executes isolated validation, scores challenge quality across 6 dimensions, and benchmarks diversity and repeatability.

---

## Key Capabilities

- **Safe Repository Ingestion (`core/repository_manager.py`)**
  - Supports `.zip` uploads (with ZipSlip / path traversal protection, symlink rejection, and size/file limits) and public `https://github.com/<owner>/<repo>` cloning via GitPython.
  - Filters `.git`, virtual environments, `node_modules`, caches, and binary artifacts.
  - Scrubs `.env`, keys, and credential files before storage or AI context construction.
  - Keeps original repositories untouched by executing validation inside isolated temporary working copies.
- **AST-Powered Repository Analyzer (`core/analyzer.py`)**
  - Detects languages, frameworks, and dependencies (`requirements.txt`, `pyproject.toml`, `package.json`).
  - Parses Python ASTs to inventory classes, methods, functions, complexity, docstrings, TODOs, and existing test files.
  - Identifies existing features and concrete opportunities for new feature development.
- **Challenge, Reference Solution & Independent Test Generators**
  - **OpenAI API Mode**: Uses `OPENAI_API_KEY` (with optional `seed` for reproducibility) to generate codebase-specific challenges, file-level reference implementations, and independent Pytest suites written from challenge specifications rather than implementation internals.
  - **Deterministic Fallback Mode**: Works out of the box with zero API keys using AST-grounded challenge archetypes and fixed-seed determinism, clearly labeled in the UI and database.
- **Isolated Validation Engine (`core/validator.py`)**
  - Applies reference changes onto an isolated temporary copy and runs Pytest on both generated tests and existing repository tests.
  - Uses Docker isolation (`--network=none`, memory/CPU limits) when a Docker daemon is available; otherwise runs in a secret-stripped subprocess and **explicitly labels** execution as `Non-Sandboxed Local Subprocess (Docker unavailable)`.
- **6-Dimension Quality Evaluation (`core/quality_evaluator.py`)**
  - Scores challenges out of 100 across Requirement Completeness (20), Realism (15), Test Coverage (20), Reference Solution Validity (15), Repository Relevance (15), and Edge-Case Coverage (15).
- **Diversity & Repeatability Benchmarks (`core/benchmark.py`)**
  - Measures pairwise challenge similarity, duplicate detection, deterministic seed repeatability, solution/test pass rates, and file coverage, exporting JSON & CSV reports to `generated/reports/`.
- **Persistence & Dark SaaS Dashboard (`database/db.py`, `app.py`, `ui/`)**
  - Stores repositories, challenges, solutions, test suites, validations, and benchmarks in SQLite (`generated/codeforge.db`) and exports individual challenge JSON files to `generated/challenges/`.

---

## Project Structure

```text
codeforge/
├── app.py                     # Streamlit entry point (7-page dark SaaS UI)
├── requirements.txt
├── .env.example
├── README.md
├── core/
│   ├── config.py              # Env config, secret scrubbing, logging
│   ├── repository_manager.py  # Safe ZIP extraction, GitHub clone, isolated copies
│   ├── analyzer.py            # Python AST & dependency/framework analyzer
│   ├── challenge_generator.py # OpenAI + deterministic AST fallback challenges
│   ├── solution_generator.py  # Reference solution synthesis & unified diffs
│   ├── test_generator.py      # Independent Pytest suite generator
│   ├── validator.py           # Docker / subprocess Pytest validation engine
│   ├── quality_evaluator.py   # 6-dimension 0–100 quality scorer
│   └── benchmark.py           # Diversity, duplicate & repeatability benchmarks
├── database/
│   └── db.py                  # SQLite persistence & JSON exporter
├── ui/
│   ├── styles.py              # Dark theme CSS, badges, pipeline bar
│   ├── dashboard.py
│   ├── repository_page.py
│   ├── challenge_page.py
│   ├── validation_page.py
│   ├── benchmark_page.py
│   └── history_page.py
├── sample_repo/               # Bundled TaskFlow Python sample repository
├── generated/
│   ├── challenges/            # Exported challenge JSON files
│   └── reports/               # Benchmark JSON and CSV reports
└── tests/
    ├── test_analyzer.py
    ├── test_generator.py
    └── test_validator.py
```

---

## Setup & Installation

> Recommended: Python 3.11+ (tested on Python 3.9.6+ as well).

1. **Create and activate a virtual environment**
   ```bash
   cd codeforge
   python3 -m venv .venv
   source .venv/bin/activate
   ```

2. **Install dependencies**
   ```bash
   pip install -r requirements.txt
   ```

3. **Configure environment variables (optional for fallback mode)**
   ```bash
   cp .env.example .env
   # Edit .env to set OPENAI_API_KEY if you want OpenAI-powered generation.
   # If left unset, CodeForge automatically runs in Deterministic Fallback Mode.
   ```

---

## Running CodeForge

### Option A: Apple-Inspired React + Motion Web App (Recommended)

Start the FastAPI backend + built React production frontend:

```bash
.venv/bin/python -m uvicorn api.server:app --host 127.0.0.1 --port 8000
```

Then open `http://127.0.0.1:8000` in your browser.

For frontend development with hot reload:
```bash
cd frontend && npm run dev
```

### Option B: Streamlit Dashboard

```bash
.venv/bin/streamlit run app.py
```

Then follow the workflow in the UI:
1. Open **Repository Analyzer** and upload a `.zip`, enter a public GitHub URL, or click **Load & Analyze Sample Repository**.
2. Open **Generate Challenges** and click **Generate Challenges** to create 3 distinct tasks.
3. Open **Reference Solutions**, select a challenge, and click **Generate Reference Implementation**.
4. Open **Test & Validation**, click **1. Generate Pytest Suite**, then **2. Run Isolated Validation** to execute Pytest and view the quality breakdown.
5. Open **Benchmark Results** to run multi-challenge diversity and fixed-seed repeatability experiments.

---

## Running Automated Tests

```bash
.venv/bin/python -m pytest -v tests/ sample_repo/tests/
```

---

## Known Limitations

- **AST & Test Execution Language Scope**: Language/file detection supports multiple languages, while deep AST symbol analysis and automated test execution target **Python** repositories using Pytest.
- **Docker Sandboxing**: Isolated Docker execution requires a running Docker daemon. When Docker is unavailable, CodeForge falls back to a secret-stripped local subprocess and displays a prominent non-sandboxed warning.
- **External Dependencies in Uploaded Repos**: If an external repository requires third-party packages not installed in the active environment (when running without Docker), existing repository tests may fail with `ModuleNotFoundError`, which the Validation Engine surfaces in its error report.
