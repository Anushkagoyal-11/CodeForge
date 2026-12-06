"""FastAPI REST API exposing the complete CodeForge analysis, generation, validation, and benchmark pipeline."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, List, Optional

from fastapi import FastAPI, File, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, PlainTextResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from core.analyzer import AnalyzerError, RepositoryAnalysis, RepositoryAnalyzer
from core.benchmark import BenchmarkRunner
from core.challenge_generator import ChallengeGenerator, GenerationError
from core.config import Config, get_config, get_logger
from core.quality_evaluator import QualityEvaluator
from core.repository_manager import RepositoryError, RepositoryManager
from core.solution_generator import SolutionGenerator
from core.test_generator import TestGenerator
from core.validator import ValidationEngine, is_docker_available
from database.db import DatabaseManager

logger = get_logger(__name__)

app = FastAPI(
    title="CodeForge API",
    version="1.0.0",
    description="Automated coding challenge generation, reference implementation, and isolated Pytest validation API.",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:5173",
        "http://127.0.0.1:5173",
        "http://localhost:4173",
        "http://127.0.0.1:4173",
        "http://localhost:8000",
        "http://127.0.0.1:8000",
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


class GitHubIngestRequest(BaseModel):
    url: str = Field(..., min_length=1)


class GenerateChallengesRequest(BaseModel):
    repo_id: str
    count: int = Field(default=3, ge=1, le=6)
    seed: int = Field(default=42, ge=0, le=999999)
    mode: str = Field(default="auto")


class ModeRequest(BaseModel):
    mode: str = Field(default="auto")


class BenchmarkRunRequest(BaseModel):
    repo_id: str
    count: int = Field(default=5, ge=2, le=8)
    seed: int = Field(default=42, ge=0, le=999999)
    mode: str = Field(default="auto")
    similarity_threshold: float = Field(default=0.65, ge=0.3, le=0.95)
    execute_validation: bool = True
    check_repeatability: bool = True


def _deps() -> tuple[Config, DatabaseManager]:
    cfg = get_config()
    db = DatabaseManager(config=cfg)
    return cfg, db


@app.get("/api/health")
def health() -> Dict[str, Any]:
    cfg, _ = _deps()
    docker_ok = cfg.prefer_docker and is_docker_available()
    return {
        "status": "ok",
        "openai_configured": cfg.has_openai_key,
        "openai_model": cfg.openai_model,
        "docker_available": docker_ok,
        "execution_mode": "docker_sandbox" if docker_ok else "local_subprocess_non_sandboxed",
        "sandbox_label": (
            f"Docker Isolated Container ({cfg.docker_image})"
            if docker_ok
            else "Non-Sandboxed Local Subprocess (Docker unavailable)"
        ),
    }


@app.get("/api/dashboard")
def dashboard() -> Dict[str, Any]:
    cfg, db = _deps()
    stats = db.get_dashboard_stats()
    repos = db.list_repositories(limit=12)
    challenges_raw = db.list_challenges(limit=20)
    validations_raw = db.list_validations(limit=12)
    benchmarks_raw = db.list_benchmarks(limit=8)

    recent_challenges = []
    for row in challenges_raw:
        ch = row["challenge"]
        qual = row["quality"]
        val = db.get_latest_validation(ch.id)
        recent_challenges.append(
            {
                "challenge": ch.to_dict(),
                "quality": qual.to_dict() if qual else None,
                "validation": val.to_dict() if val else None,
            }
        )

    latest_validations = [
        {
            "challenge_title": item.get("challenge_title") or item["report"].challenge_id,
            "report": item["report"].to_dict(),
        }
        for item in validations_raw
    ]

    latest_analysis = json.loads(repos[0]["analysis_json"]) if repos else None
    latest_bundle_extras: Dict[str, Any] = {"solution": None, "test_suite": None}
    if recent_challenges:
        first_cid = recent_challenges[0]["challenge"]["id"]
        first_sol = db.get_solution(first_cid)
        first_suite = db.get_test_suite(first_cid)
        latest_bundle_extras = {
            "solution": first_sol.to_dict() if first_sol else None,
            "test_suite": first_suite.to_dict() if first_suite else None,
        }

    return {
        "stats": stats,
        "repositories": [
            {
                "repo_id": r["repo_id"],
                "name": r["name"],
                "source_type": r["source_type"],
                "source_value": r["source_value"],
                "primary_language": r["primary_language"],
                "total_files": r["total_files"],
                "total_lines": r["total_lines"],
                "created_at": r["created_at"],
            }
            for r in repos
        ],
        "latest_analysis": latest_analysis,
        "latest_bundle": latest_bundle_extras,
        "recent_challenges": recent_challenges,
        "latest_validations": latest_validations,
        "latest_benchmark": benchmarks_raw[0]["data"] if benchmarks_raw else None,
        "runtime": health(),
    }


@app.get("/api/repositories")
def list_repositories() -> List[Dict[str, Any]]:
    _, db = _deps()
    repos = db.list_repositories(limit=40)
    return [
        {
            "repo_id": r["repo_id"],
            "name": r["name"],
            "source_type": r["source_type"],
            "source_value": r["source_value"],
            "primary_language": r["primary_language"],
            "total_files": r["total_files"],
            "total_lines": r["total_lines"],
            "created_at": r["created_at"],
        }
        for r in repos
    ]


@app.get("/api/repositories/{repo_id}")
def get_repository(repo_id: str) -> Dict[str, Any]:
    _, db = _deps()
    analysis = db.get_analysis(repo_id)
    if analysis is None:
        raise HTTPException(status_code=404, detail=f"Repository '{repo_id}' not found.")
    return {"analysis": analysis.to_dict()}


@app.post("/api/repositories/sample")
def ingest_sample() -> Dict[str, Any]:
    cfg, db = _deps()
    try:
        ws = RepositoryManager(cfg).ingest_local_directory(
            cfg.sample_repo_dir, name="taskflow-sample", source_type="sample"
        )
        analysis = RepositoryAnalyzer(cfg).analyze(ws)
        db.save_repository(ws, analysis)
        return {"workspace": ws.to_dict(), "analysis": analysis.to_dict()}
    except (RepositoryError, AnalyzerError) as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.post("/api/repositories/github")
def ingest_github(body: GitHubIngestRequest) -> Dict[str, Any]:
    cfg, db = _deps()
    try:
        ws = RepositoryManager(cfg).ingest_github(body.url)
        analysis = RepositoryAnalyzer(cfg).analyze(ws)
        db.save_repository(ws, analysis)
        return {"workspace": ws.to_dict(), "analysis": analysis.to_dict()}
    except (RepositoryError, AnalyzerError) as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.post("/api/repositories/zip")
async def ingest_zip(file: UploadFile = File(...)) -> Dict[str, Any]:
    cfg, db = _deps()
    try:
        raw_bytes = await file.read()
        ws = RepositoryManager(cfg).ingest_zip(raw_bytes, filename=file.filename or "upload.zip")
        analysis = RepositoryAnalyzer(cfg).analyze(ws)
        db.save_repository(ws, analysis)
        return {"workspace": ws.to_dict(), "analysis": analysis.to_dict()}
    except (RepositoryError, AnalyzerError) as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.post("/api/challenges/generate")
def generate_challenges(body: GenerateChallengesRequest) -> Dict[str, Any]:
    cfg, db = _deps()
    analysis = db.get_analysis(body.repo_id)
    if analysis is None:
        raise HTTPException(status_code=404, detail=f"Repository '{body.repo_id}' not found.")

    try:
        challenges = ChallengeGenerator(cfg).generate(
            analysis=analysis,
            count=body.count,
            seed=body.seed,
            mode=body.mode,
        )
    except GenerationError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    evaluator = QualityEvaluator()
    items = []
    for ch in challenges:
        qual = evaluator.evaluate(ch, analysis)
        db.save_challenge(ch, quality=qual)
        items.append({"challenge": ch.to_dict(), "quality": qual.to_dict()})
    return {"challenges": items}


@app.get("/api/challenges")
def list_challenges(repo_id: Optional[str] = None) -> Dict[str, Any]:
    _, db = _deps()
    rows = db.list_challenges(repo_id=repo_id, limit=100)
    repos = {r["repo_id"]: r["name"] for r in db.list_repositories(limit=100)}
    items = []
    for row in rows:
        ch = row["challenge"]
        qual = row["quality"]
        val = db.get_latest_validation(ch.id)
        sol = db.get_solution(ch.id)
        suite = db.get_test_suite(ch.id)
        items.append(
            {
                "repo_name": repos.get(ch.repo_id, ch.repo_id),
                "challenge": ch.to_dict(),
                "quality": qual.to_dict() if qual else None,
                "validation": val.to_dict() if val else None,
                "has_solution": sol is not None,
                "has_tests": suite is not None,
            }
        )
    return {"items": items}


@app.get("/api/challenges/{challenge_id}")
def get_challenge_bundle(challenge_id: str) -> Dict[str, Any]:
    _, db = _deps()
    ch = db.get_challenge(challenge_id)
    if ch is None:
        raise HTTPException(status_code=404, detail=f"Challenge '{challenge_id}' not found.")
    analysis = db.get_analysis(ch.repo_id)
    sol = db.get_solution(challenge_id)
    suite = db.get_test_suite(challenge_id)
    val = db.get_latest_validation(challenge_id)
    qual = (
        QualityEvaluator().evaluate(ch, analysis, solution=sol, test_suite=suite, validation=val)
        if analysis
        else None
    )
    return {
        "challenge": ch.to_dict(),
        "analysis": analysis.to_dict() if analysis else None,
        "solution": sol.to_dict() if sol else None,
        "test_suite": suite.to_dict() if suite else None,
        "validation": val.to_dict() if val else None,
        "quality": qual.to_dict() if qual else None,
    }


@app.post("/api/challenges/{challenge_id}/solution")
def generate_solution(challenge_id: str, body: ModeRequest) -> Dict[str, Any]:
    cfg, db = _deps()
    ch = db.get_challenge(challenge_id)
    if ch is None:
        raise HTTPException(status_code=404, detail=f"Challenge '{challenge_id}' not found.")
    analysis = db.get_analysis(ch.repo_id)
    if analysis is None:
        raise HTTPException(status_code=404, detail=f"Analysis for '{ch.repo_id}' not found.")

    try:
        sol = SolutionGenerator(cfg).generate(ch, analysis, mode=body.mode)
    except GenerationError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    db.save_solution(sol)
    suite = db.get_test_suite(challenge_id)
    val = db.get_latest_validation(challenge_id)
    qual = QualityEvaluator().evaluate(ch, analysis, solution=sol, test_suite=suite, validation=val)
    db.update_challenge_quality(challenge_id, qual)
    return {"solution": sol.to_dict(), "quality": qual.to_dict()}


@app.post("/api/challenges/{challenge_id}/tests")
def generate_tests(challenge_id: str, body: ModeRequest) -> Dict[str, Any]:
    cfg, db = _deps()
    ch = db.get_challenge(challenge_id)
    if ch is None:
        raise HTTPException(status_code=404, detail=f"Challenge '{challenge_id}' not found.")
    analysis = db.get_analysis(ch.repo_id)
    if analysis is None:
        raise HTTPException(status_code=404, detail=f"Analysis for '{ch.repo_id}' not found.")

    sol = db.get_solution(challenge_id)
    target_files = [fc.path for fc in sol.file_changes] if sol else ch.relevant_files
    try:
        suite = TestGenerator(cfg).generate(ch, analysis, target_files=target_files, mode=body.mode)
    except GenerationError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    db.save_test_suite(suite)
    val = db.get_latest_validation(challenge_id)
    qual = QualityEvaluator().evaluate(ch, analysis, solution=sol, test_suite=suite, validation=val)
    db.update_challenge_quality(challenge_id, qual)
    return {"test_suite": suite.to_dict(), "quality": qual.to_dict()}


@app.post("/api/challenges/{challenge_id}/validate")
def validate_challenge(challenge_id: str) -> Dict[str, Any]:
    cfg, db = _deps()
    ch = db.get_challenge(challenge_id)
    if ch is None:
        raise HTTPException(status_code=404, detail=f"Challenge '{challenge_id}' not found.")
    analysis = db.get_analysis(ch.repo_id)
    if analysis is None:
        raise HTTPException(status_code=404, detail=f"Analysis for '{ch.repo_id}' not found.")
    sol = db.get_solution(challenge_id)
    if sol is None:
        raise HTTPException(status_code=400, detail="Generate a reference solution before running validation.")
    suite = db.get_test_suite(challenge_id)
    if suite is None:
        raise HTTPException(status_code=400, detail="Generate an automated Pytest suite before running validation.")

    report = ValidationEngine(cfg).validate(analysis, sol, suite)
    db.save_validation(report)
    qual = QualityEvaluator().evaluate(ch, analysis, solution=sol, test_suite=suite, validation=report)
    db.update_challenge_quality(challenge_id, qual)
    return {"validation": report.to_dict(), "quality": qual.to_dict()}


@app.post("/api/benchmarks/run")
def run_benchmark(body: BenchmarkRunRequest) -> Dict[str, Any]:
    cfg, db = _deps()
    analysis = db.get_analysis(body.repo_id)
    if analysis is None:
        raise HTTPException(status_code=404, detail=f"Repository '{body.repo_id}' not found.")
    try:
        report = BenchmarkRunner(cfg).run(
            analysis=analysis,
            count=body.count,
            seed=body.seed,
            mode=body.mode,
            similarity_threshold=body.similarity_threshold,
            execute_validation=body.execute_validation,
            check_repeatability=body.check_repeatability,
        )
    except GenerationError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    db.save_benchmark(report)
    return {"benchmark": report.to_dict()}


@app.get("/api/benchmarks")
def list_benchmarks() -> Dict[str, Any]:
    _, db = _deps()
    rows = db.list_benchmarks(limit=25)
    return {"benchmarks": [r["data"] for r in rows]}


@app.get("/api/benchmarks/{benchmark_id}/download/{fmt}")
def download_benchmark(benchmark_id: str, fmt: str):
    cfg, _ = _deps()
    if fmt not in {"json", "csv"}:
        raise HTTPException(status_code=400, detail="Format must be 'json' or 'csv'.")
    safe_id = Path(benchmark_id).name
    target = (cfg.reports_dir / f"{safe_id}.{fmt}").resolve()
    target.relative_to(cfg.reports_dir.resolve())
    if not target.is_file():
        raise HTTPException(status_code=404, detail="Benchmark export file not found.")
    media_type = "application/json" if fmt == "json" else "text/csv"
    return FileResponse(path=str(target), media_type=media_type, filename=target.name)


FRONTEND_DIST = Path(__file__).resolve().parent.parent / "frontend" / "dist"
if FRONTEND_DIST.is_dir():
    assets_dir = FRONTEND_DIST / "assets"
    if assets_dir.is_dir():
        app.mount("/assets", StaticFiles(directory=str(assets_dir)), name="assets")

    @app.get("/{full_path:path}")
    def serve_spa(full_path: str):
        if full_path.startswith("api/"):
            raise HTTPException(status_code=404, detail="API endpoint not found.")
        candidate = (FRONTEND_DIST / full_path).resolve()
        if full_path and candidate.is_file() and FRONTEND_DIST.resolve() in candidate.parents:
            return FileResponse(str(candidate))
        return FileResponse(str(FRONTEND_DIST / "index.html"))
