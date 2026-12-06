"""Security, verification gate, mutation testing, and upgraded FastAPI route tests."""

from __future__ import annotations

import io
import zipfile
from pathlib import Path

from fastapi.testclient import TestClient

from api.server import app
from core.analyzer import RepositoryAnalyzer
from core.challenge_generator import ChallengeGenerator
from core.config import Config
from core.repository_manager import RepositoryManager
from core.solution_generator import SolutionGenerator
from core.test_generator import TestGenerator
from core.validator import ValidationEngine
from evaluation.mutation.mutator import MutationTester
from infrastructure.sandbox.docker_runner import build_docker_pytest_command
from services.challenge_generation.verifier import ChallengeVerificationGate, build_requirement_traceability


def _build_mini_repo(root: Path) -> Path:
    repo = root / "mini_repo"
    (repo / "pkg").mkdir(parents=True, exist_ok=True)
    (repo / "tests").mkdir(parents=True, exist_ok=True)
    (repo / "pkg" / "__init__.py").write_text("", encoding="utf-8")
    (repo / "pkg" / "calc.py").write_text(
        '''"""Calculator utilities."""


def divide(a: float, b: float) -> float:
    if b == 0:
        raise ValueError("Zero divisor")
    return a / b
''',
        encoding="utf-8",
    )
    (repo / "tests" / "test_calc.py").write_text(
        '''from pkg.calc import divide


def test_divide():
    assert divide(10, 2) == 5
''',
        encoding="utf-8",
    )
    return repo


def test_docker_sandbox_command_has_required_hardening(tmp_path: Path):
    cmd = build_docker_pytest_command(tmp_path, ["tests/test_x.py"], junit_filename="junit.xml")
    joined = " ".join(cmd)
    assert "--network=none" in cmd
    assert "--read-only" in cmd
    assert "--cap-drop=ALL" in cmd
    assert "--security-opt=no-new-privileges" in cmd
    assert "--pids-limit=64" in cmd
    assert "--memory=512m" in cmd
    assert "--cpus=1" in cmd
    assert "65534:65534" in cmd
    assert str(Path.home()) not in joined or str(tmp_path).startswith(str(Path.home()))


def test_validator_and_mutator_block_execution_when_sandbox_unavailable(tmp_path: Path, monkeypatch):
    repo = _build_mini_repo(tmp_path)
    monkeypatch.setattr("core.validator.is_docker_available", lambda: False)
    monkeypatch.setattr("evaluation.mutation.mutator.is_docker_available", lambda: False)

    cfg_strict = Config(base_dir=tmp_path, prefer_docker=True, allow_unsafe_local_for_tests=False)
    ws = RepositoryManager(cfg_strict).ingest_local_directory(repo, name="mini_repo")
    analysis = RepositoryAnalyzer().analyze(ws)
    ch = ChallengeGenerator(cfg_strict).generate(analysis, count=1, seed=42, mode="fallback")[0]
    sol = SolutionGenerator(cfg_strict).generate(ch, analysis, mode="fallback")
    suite = TestGenerator(cfg_strict).generate(ch, analysis, mode="fallback")

    val_report = ValidationEngine(cfg_strict).validate(analysis, sol, suite)
    assert val_report.overall_status == "UNAVAILABLE"
    assert "VALIDATION UNAVAILABLE — SANDBOX NOT AVAILABLE" in val_report.sandbox_label or any(
        "VALIDATION UNAVAILABLE — SANDBOX NOT AVAILABLE" in msg for msg in val_report.error_messages
    )

    mut_report = MutationTester(cfg_strict).run(analysis, sol, suite, max_mutants=2)
    assert mut_report.status == "sandbox_unavailable"


def test_mutation_tester_and_verification_gates_when_local_test_flag_enabled(tmp_path: Path, monkeypatch):
    repo = _build_mini_repo(tmp_path)
    monkeypatch.setattr("evaluation.mutation.mutator.is_docker_available", lambda: False)

    cfg_test = Config(base_dir=tmp_path, prefer_docker=False, allow_unsafe_local_for_tests=True)
    ws = RepositoryManager(cfg_test).ingest_local_directory(repo, name="mini_repo")
    analysis = RepositoryAnalyzer().analyze(ws)
    ch = ChallengeGenerator(cfg_test).generate(analysis, count=1, seed=7, mode="fallback")[0]
    sol = SolutionGenerator(cfg_test).generate(ch, analysis, mode="fallback")
    suite = TestGenerator(cfg_test).generate(ch, analysis, mode="fallback")

    gate_summary = ChallengeVerificationGate().verify(ch, analysis, existing_challenges=[])
    assert gate_summary.accepted is True
    assert all(c["passed"] for c in gate_summary.to_dict()["checks"])

    trace = build_requirement_traceability(ch, suite.test_code)
    assert len(trace) >= 1

    # Mutation testing with controlled test flag executes real AST mutants
    mut = MutationTester(cfg_test).run(analysis, sol, suite, max_mutants=3)
    assert mut.status in ("completed", "skipped")


def test_api_routes_security_pagination_and_tutor():
    client = TestClient(app)

    # Load bundled sample
    res = client.post("/api/repositories/sample")
    assert res.status_code == 200
    assert "X-Request-ID" in res.headers
    repo_id = res.json()["analysis"]["repo_id"]

    # Path traversal and secret file rejection
    assert client.get(f"/api/repositories/{repo_id}/file?path=../../etc/passwd").status_code in (400, 403)
    assert client.get(f"/api/repositories/{repo_id}/file?path=.env").status_code == 403

    # Knowledge Graph endpoint
    g_res = client.get(f"/api/repositories/{repo_id}/graph")
    assert g_res.status_code == 200
    assert g_res.json()["graph"]["node_count"] >= 1

    # Retrieval endpoint
    r_res = client.post(
        f"/api/repositories/{repo_id}/retrieve",
        json={"query": "TaskManager schedule workflow"},
    )
    assert r_res.status_code == 200
    assert len(r_res.json()["chunks"]) >= 1

    # Tutor endpoint
    t_res = client.post(
        f"/api/repositories/{repo_id}/tutor",
        json={"question": "What does this project do?", "mode": "fallback"},
    )
    assert t_res.status_code == 200
    assert len(t_res.json()["response"]["citations"]) >= 1

    # Learning path + progress endpoints
    l_res = client.get(f"/api/repositories/{repo_id}/learn")
    assert l_res.status_code == 200
    assert l_res.json()["learning_path"]["total_stages"] == 10

    p_res = client.post(
        f"/api/repositories/{repo_id}/learn/progress",
        json={"completed_stages": [1]},
    )
    assert p_res.status_code == 200
    assert p_res.json()["learning_path"]["completed_count"] == 1

    # Paginated challenges endpoint
    c_res = client.get("/api/challenges?page=1&page_size=5")
    assert c_res.status_code == 200
    assert "total" in c_res.json()
    assert c_res.json()["page"] == 1

    # Settings must expose safe runtime/limits config and never leak secrets
    s_res = client.get("/api/settings")
    assert s_res.status_code == 200
    assert "runtime" in s_res.json()
    assert "limits" in s_res.json()
    assert "sk-" not in str(s_res.json())

    # Streaming zip check rejects bad extension
    bad_zip = io.BytesIO(b"not a zip")
    z_res = client.post(
        "/api/repositories/zip",
        files={"file": ("evil.txt", bad_zip, "text/plain")},
    )
    assert z_res.status_code == 400

    # Oversized header fast rejection or valid small zip check
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        zf.writestr("sample/hello.py", "def hi():\n    return 'hi'\n")
    buf.seek(0)
    ok_zip = client.post(
        "/api/repositories/zip",
        files={"file": ("hello.zip", buf, "application/zip")},
    )
    assert ok_zip.status_code == 200
