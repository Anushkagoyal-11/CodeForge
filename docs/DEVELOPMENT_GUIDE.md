# Development Guide

## Local Prerequisites

- Python `>= 3.9` with virtual environment at `.venv/`
- Node.js `>= 20` and `npm`
- Optional: Docker Desktop / Engine (required for running sandboxed challenge validation and mutation testing)
- Optional: `clang` (enables full C++ AST parsing; present on macOS Xcode Command Line Tools)

## Environment Setup

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt

cd frontend
npm install
cd ..
```

Optional `.env`:
```env
OPENAI_API_KEY=sk-...
OPENAI_MODEL=gpt-4o-mini
CODEFORGE_PREFER_DOCKER=true
```

## Running CodeForge Locally

```bash
# Start FastAPI backend (port 8000)
.venv/bin/python -m uvicorn api.server:app --reload --port 8000

# In another terminal, start Vite frontend dev server (port 5173)
cd frontend && npm run dev
```

Or build the frontend once (`cd frontend && npm run build`) and serve both API and static UI directly from FastAPI on `http://localhost:8000`.
