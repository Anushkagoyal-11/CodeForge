"""FastAPI integration tests covering the complete REST API pipeline."""

from __future__ import annotations

from pathlib import Path

from fastapi.testclient import TestClient

from api.server import app


def test_api_health_and_dashboard():
    client = TestClient(app)
    health_res = client.get("/api/health")
    assert health_res.status_code == 200
    assert health_res.json()["status"] == "ok"

    dash_res = client.get("/api/dashboard")
    assert dash_res.status_code == 200
    payload = dash_res.json()
    assert "stats" in payload
    assert "runtime" in payload


def test_api_full_challenge_validation_and_benchmark_flow(tmp_path: Path, monkeypatch):
    monkeypatch.setenv("CODEFORGE_DB_PATH", str(tmp_path / "api_test.db"))
    client = TestClient(app)

    # 1. Ingest bundled sample repo
    ingest_res = client.post("/api/repositories/sample")
    assert ingest_res.status_code == 200
    repo_id = ingest_res.json()["analysis"]["repo_id"]

    # 2. Generate 3 deterministic challenges
    chg_res = client.post(
        "/api/challenges/generate",
        json={"repo_id": repo_id, "count": 3, "seed": 42, "mode": "fallback"},
    )
    assert chg_res.status_code == 200
    challenges = chg_res.json()["challenges"]
    assert len(challenges) == 3
    cid = challenges[0]["challenge"]["id"]

    # 3. Generate reference solution
    sol_res = client.post(f"/api/challenges/{cid}/solution", json={"mode": "fallback"})
    assert sol_res.status_code == 200
    assert len(sol_res.json()["solution"]["file_changes"]) >= 1

    # 4. Generate independent Pytest suite
    test_res = client.post(f"/api/challenges/{cid}/tests", json={"mode": "fallback"})
    assert test_res.status_code == 200
    assert test_res.json()["test_suite"]["test_count"] >= 4

    # 5. Execute isolated validation (strict sandbox check when Docker is unavailable)
    val_res = client.post(f"/api/challenges/{cid}/validate")
    assert val_res.status_code == 200
    validation = val_res.json()["validation"]
    assert validation["overall_status"] in {"VALIDATED", "UNAVAILABLE"}
    if validation["overall_status"] == "VALIDATED":
        assert validation["passed_tests"] == validation["total_tests"]
    else:
        assert "VALIDATION UNAVAILABLE" in validation["sandbox_label"]

    # 6. Fetch bundle & verify
    bundle_res = client.get(f"/api/challenges/{cid}")
    assert bundle_res.status_code == 200
    assert bundle_res.json()["validation"]["overall_status"] == validation["overall_status"]

    # 7. Run benchmark & check CSV download
    bench_res = client.post(
        "/api/benchmarks/run",
        json={
            "repo_id": repo_id,
            "count": 3,
            "seed": 42,
            "mode": "fallback",
            "similarity_threshold": 0.65,
            "execute_validation": True,
            "check_repeatability": True,
        },
    )
    assert bench_res.status_code == 200
    bench = bench_res.json()["benchmark"]
    assert bench["unique_count"] == 3
    assert bench["repeatability_verified"] is True

    csv_res = client.get(f"/api/benchmarks/{bench['benchmark_id']}/download/csv")
    assert csv_res.status_code == 200
    assert "challenge_id" in csv_res.text
