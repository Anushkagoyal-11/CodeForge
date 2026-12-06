"""FastAPI REST API exposing the complete CodeForge analysis, generation, validation, and benchmark pipeline."""

from __future__ import annotations

import json
import time
import uuid
from pathlib import Path
from typing import Any, Dict, List, Optional

from fastapi import FastAPI, File, HTTPException, Query, Request, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from core.analyzer import AnalyzerError, RepositoryAnalysis, RepositoryAnalyzer
from core.benchmark import BenchmarkRunner
from core.challenge_generator import ChallengeGenerator, GenerationError
from core.config import Config, get_config, get_logger, is_secret_filename, redact_secrets
from core.quality_evaluator import QualityEvaluator
from core.repository_manager import RepositoryError, RepositoryManager
from core.solution_generator import SolutionGenerator
from core.test_generator import TestGenerator
from core.validator import ValidationEngine
from database.db import DatabaseManager
from evaluation.mutation.mutator import MutationTester
from infrastructure.sandbox.docker_runner import is_docker_available
from services.knowledge_graph.graph import KnowledgeGraph
from services.repository_tutor.learning_path import build_learning_path
from services.repository_tutor.tutor import RepositoryTutor
from services.retrieval.retriever import CodeRetriever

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


@app.middleware("http")
async def request_id_middleware(request: Request, call_next):
    req_id = request.headers.get("X-Request-ID") or uuid.uuid4().hex[:12]
    request.state.request_id = req_id
    started = time.perf_counter()
    try:
        response = await call_next(request)
    except Exception as exc:
        logger.exception("Unhandled error [%s] %s %s", req_id, request.method, request.url.path)
        return JSONResponse(
            status_code=500,
            content={"detail": f"Internal server error ({type(exc).__name__})", "request_id": req_id},
            headers={"X-Request-ID": req_id},
        )
    response.headers["X-Request-ID"] = req_id
    response.headers["X-Response-Time-Ms"] = f"{(time.perf_counter() - started) * 1000:.1f}"
    return response


class GitHubIngestRequest(BaseModel):
    url: str = Field(..., min_length=1)


class RetrieveRequest(BaseModel):
    query: str = Field(..., min_length=1)
    focus_file: Optional[str] = None
    max_results: int = Field(default=6, ge=1, le=20)


class TutorAskRequest(BaseModel):
    question: str = Field(..., min_length=1)
    focus_file: Optional[str] = None
    mode: str = Field(default="auto")


class LearnProgressRequest(BaseModel):
    completed_stages: List[int] = Field(default_factory=list)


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
        "execution_mode": "docker_sandbox" if docker_ok else "sandbox_unavailable",
        "sandbox_label": (
            f"Docker Hardened Sandbox ({cfg.docker_image})"
            if docker_ok
            else "VALIDATION UNAVAILABLE — SANDBOX NOT AVAILABLE"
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
        chunks: List[bytes] = []
        total_read = 0
        while True:
            chunk = await file.read(65536)
            if not chunk:
                break
            total_read += len(chunk)
            if total_read > cfg.max_repo_bytes:
                raise RepositoryError(
                    f"Uploaded ZIP exceeds maximum allowed size of {cfg.max_repo_size_mb} MB."
                )
            chunks.append(chunk)
        raw_bytes = b"".join(chunks)
        ws = RepositoryManager(cfg).ingest_zip(raw_bytes, filename=file.filename or "upload.zip")
        analysis = RepositoryAnalyzer(cfg).analyze(ws)
        db.save_repository(ws, analysis)
        return {"workspace": ws.to_dict(), "analysis": analysis.to_dict()}
    except (RepositoryError, AnalyzerError) as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.get("/api/repositories/{repo_id}/graph")
def get_repository_graph(
    repo_id: str,
    symbol: Optional[str] = None,
    file: Optional[str] = None,
) -> Dict[str, Any]:
    _, db = _deps()
    analysis = db.get_analysis(repo_id)
    if analysis is None:
        raise HTTPException(status_code=404, detail=f"Repository '{repo_id}' not found.")
    kg = (
        KnowledgeGraph.from_dict(analysis.knowledge_graph)
        if analysis.knowledge_graph
        else KnowledgeGraph(repo_id)
    )
    payload: Dict[str, Any] = {
        "graph": kg.to_dict(),
        "hierarchies": kg.explore_class_hierarchy(),
    }
    if symbol:
        payload["impact"] = kg.find_impacted_components(symbol)
        payload["flows"] = kg.trace_execution_flows(symbol)
        payload["callers"] = kg.find_callers(symbol)
        payload["tests"] = kg.find_tests_for_symbol(symbol)
    if file:
        payload["related_files"] = kg.find_related_files(file)
        payload["module_dependencies"] = kg.find_module_dependencies(file)
    return payload


@app.get("/api/repositories/{repo_id}/file")
def read_repository_file(repo_id: str, path: str = Query(..., min_length=1)) -> Dict[str, Any]:
    _, db = _deps()
    analysis = db.get_analysis(repo_id)
    if analysis is None:
        raise HTTPException(status_code=404, detail=f"Repository '{repo_id}' not found.")
    root = Path(analysis.root_path).resolve()
    rel = path.strip().replace("\\", "/")
    if rel.startswith("/") or ".." in Path(rel).parts or is_secret_filename(Path(rel).name):
        raise HTTPException(status_code=403, detail="Access to requested path is forbidden.")
    target = (root / rel).resolve()
    try:
        target.relative_to(root)
    except ValueError as exc:
        raise HTTPException(status_code=403, detail="Path escapes repository root.") from exc
    if not target.is_file():
        raise HTTPException(status_code=404, detail=f"File '{rel}' not found in repository.")
    content = redact_secrets(target.read_text(encoding="utf-8", errors="replace")[:100000])
    return {"path": rel, "content": content, "lines": len(content.splitlines())}


@app.post("/api/repositories/{repo_id}/retrieve")
def retrieve_code(repo_id: str, body: RetrieveRequest) -> Dict[str, Any]:
    cfg, db = _deps()
    analysis = db.get_analysis(repo_id)
    if analysis is None:
        raise HTTPException(status_code=404, detail=f"Repository '{repo_id}' not found.")
    chunks = CodeRetriever(config=cfg, db=db).retrieve(
        analysis=analysis,
        query=body.query,
        focus_file=body.focus_file,
        max_results=body.max_results,
    )
    return {"chunks": [c.to_dict() for c in chunks]}


@app.get("/api/repositories/{repo_id}/tutor")
def get_tutor_history(repo_id: str) -> Dict[str, Any]:
    _, db = _deps()
    analysis = db.get_analysis(repo_id)
    if analysis is None:
        raise HTTPException(status_code=404, detail=f"Repository '{repo_id}' not found.")
    return {"messages": db.list_tutor_messages(repo_id)}


@app.post("/api/repositories/{repo_id}/tutor")
def ask_tutor(repo_id: str, body: TutorAskRequest) -> Dict[str, Any]:
    cfg, db = _deps()
    analysis = db.get_analysis(repo_id)
    if analysis is None:
        raise HTTPException(status_code=404, detail=f"Repository '{repo_id}' not found.")
    history = [
        {"role": m["role"], "content": m["content"]}
        for m in db.list_tutor_messages(repo_id, limit=12)
    ]
    db.save_tutor_message(repo_id, "user", body.question, {"focus_file": body.focus_file})
    response = RepositoryTutor(config=cfg, db=db).answer(
        analysis=analysis,
        question=body.question,
        focus_file=body.focus_file,
        history=history,
        mode=body.mode,
    )
    db.save_tutor_message(
        repo_id,
        "assistant",
        response.answer_markdown,
        {
            "citations": response.citations,
            "verified_facts": response.verified_facts,
            "inferences": response.inferences,
            "follow_up_questions": response.follow_up_questions,
            "mode": response.mode,
        },
    )
    return {"response": response.to_dict()}


@app.get("/api/repositories/{repo_id}/learn")
def get_learning_path(repo_id: str) -> Dict[str, Any]:
    _, db = _deps()
    analysis = db.get_analysis(repo_id)
    if analysis is None:
        raise HTTPException(status_code=404, detail=f"Repository '{repo_id}' not found.")
    completed = db.get_learning_progress(repo_id)
    return {"learning_path": build_learning_path(analysis, completed)}


@app.post("/api/repositories/{repo_id}/learn/progress")
def update_learning_progress(repo_id: str, body: LearnProgressRequest) -> Dict[str, Any]:
    _, db = _deps()
    analysis = db.get_analysis(repo_id)
    if analysis is None:
        raise HTTPException(status_code=404, detail=f"Repository '{repo_id}' not found.")
    db.save_learning_progress(repo_id, body.completed_stages)
    return {"learning_path": build_learning_path(analysis, body.completed_stages)}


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
def list_challenges(
    repo_id: Optional[str] = None,
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=50, ge=1, le=200),
) -> Dict[str, Any]:
    _, db = _deps()
    offset = (page - 1) * page_size
    total = db.count_challenges(repo_id=repo_id)
    rows = db.list_challenges(repo_id=repo_id, limit=page_size, offset=offset)
    repos = {r["repo_id"]: r["name"] for r in db.list_repositories(limit=100)}
    items = []
    for row in rows:
        ch = row["challenge"]
        qual = row["quality"]
        val = db.get_latest_validation(ch.id)
        sol = db.get_solution(ch.id)
        suite = db.get_test_suite(ch.id)
        mut = db.get_mutation(ch.id)
        items.append(
            {
                "repo_name": repos.get(ch.repo_id, ch.repo_id),
                "challenge": ch.to_dict(),
                "quality": qual.to_dict() if qual else None,
                "validation": val.to_dict() if val else None,
                "mutation": mut,
                "has_solution": sol is not None,
                "has_tests": suite is not None,
            }
        )
    return {"total": total, "page": page, "page_size": page_size, "items": items}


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
    mut = db.get_mutation(challenge_id)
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
        "mutation": mut,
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


@app.post("/api/challenges/{challenge_id}/mutate")
def mutate_challenge(challenge_id: str) -> Dict[str, Any]:
    cfg, db = _deps()
    ch = db.get_challenge(challenge_id)
    if ch is None:
        raise HTTPException(status_code=404, detail=f"Challenge '{challenge_id}' not found.")
    analysis = db.get_analysis(ch.repo_id)
    if analysis is None:
        raise HTTPException(status_code=404, detail=f"Analysis for '{ch.repo_id}' not found.")
    sol = db.get_solution(challenge_id)
    suite = db.get_test_suite(challenge_id)
    if sol is None or suite is None:
        raise HTTPException(status_code=400, detail="Generate solution and tests before mutation testing.")

    mut_report = MutationTester(cfg).run(analysis, sol, suite).to_dict()
    db.save_mutation(mut_report)
    return {"mutation": mut_report}


@app.get("/api/settings")
def get_settings() -> Dict[str, Any]:
    cfg, _ = _deps()
    return {
        "runtime": health(),
        "limits": {
            "max_repo_size_mb": cfg.max_repo_size_mb,
            "max_files": cfg.max_files,
            "max_file_bytes": cfg.max_file_bytes,
            "test_timeout_seconds": cfg.test_timeout_seconds,
            "clone_timeout_seconds": cfg.clone_timeout_seconds,
            "prefer_docker": cfg.prefer_docker,
            "docker_image": cfg.docker_image,
            "prompt_version": cfg.prompt_version,
        },
    }


@app.post("/api/settings/cleanup")
def cleanup_artifacts(keep_latest_repos: int = Query(default=8, ge=1, le=50)) -> Dict[str, Any]:
    _, db = _deps()
    return db.cleanup_old_artifacts(keep_latest_repos=keep_latest_repos)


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
