"""Unit tests for ValidationEngine, BenchmarkRunner, and DatabaseManager."""

from __future__ import annotations

from pathlib import Path

from core.analyzer import RepositoryAnalyzer
from core.benchmark import BenchmarkRunner
from core.challenge_generator import ChallengeGenerator
from core.config import Config
from core.quality_evaluator import QualityEvaluator
from core.repository_manager import RepositoryManager
from core.solution_generator import FileChange, ReferenceSolution, SolutionGenerator
from core.test_generator import GeneratedTestSuite, TestGenerator
from core.validator import ValidationEngine
from database.db import DatabaseManager


def _make_config(tmp_path: Path) -> Config:
    return Config(
        base_dir=tmp_path,
        generated_dir=tmp_path / "generated",
        repos_dir=tmp_path / "generated" / "repos",
        challenges_dir=tmp_path / "generated" / "challenges",
        reports_dir=tmp_path / "generated" / "reports",
        sample_repo_dir=Path(__file__).resolve().parent.parent / "sample_repo",
        db_path=tmp_path / "generated" / "test.db",
        openai_api_key=None,
        prefer_docker=False,
        allow_unsafe_local_for_tests=True,
    )


def test_default_sandbox_unavailable_never_runs_host_code(tmp_path: Path):
    strict_cfg = Config(
        base_dir=tmp_path,
        generated_dir=tmp_path / "generated",
        repos_dir=tmp_path / "generated" / "repos",
        challenges_dir=tmp_path / "generated" / "challenges",
        reports_dir=tmp_path / "generated" / "reports",
        sample_repo_dir=Path(__file__).resolve().parent.parent / "sample_repo",
        db_path=tmp_path / "generated" / "strict.db",
        openai_api_key=None,
        prefer_docker=False,
        allow_unsafe_local_for_tests=False,
    )
    ws = RepositoryManager(strict_cfg).ingest_local_directory(strict_cfg.sample_repo_dir, name="taskflow")
    analysis = RepositoryAnalyzer(strict_cfg).analyze(ws)
    ch = ChallengeGenerator(strict_cfg).generate(analysis, count=1, seed=42, mode="fallback")[0]
    sol = SolutionGenerator(strict_cfg).generate(ch, analysis, mode="fallback")
    suite = TestGenerator(strict_cfg).generate(ch, analysis, mode="fallback")

    report = ValidationEngine(strict_cfg).validate(analysis, sol, suite)
    assert report.overall_status == "UNAVAILABLE"
    assert report.execution_status == "sandbox_unavailable"
    assert "VALIDATION UNAVAILABLE" in report.sandbox_label


def test_end_to_end_validation_passes_and_preserves_original_repo(tmp_path: Path):
    cfg = _make_config(tmp_path)
    ws = RepositoryManager(cfg).ingest_local_directory(cfg.sample_repo_dir, name="taskflow")
    before_files = sorted(p.relative_to(ws.root_path).as_posix() for p in ws.root_path.rglob("*") if p.is_file())

    analysis = RepositoryAnalyzer(cfg).analyze(ws)
    challenges = ChallengeGenerator(cfg).generate(analysis, count=3, seed=42, mode="fallback")
    sol_gen = SolutionGenerator(cfg)
    test_gen = TestGenerator(cfg)
    validator = ValidationEngine(cfg)

    for ch in challenges:
        sol = sol_gen.generate(ch, analysis, mode="fallback")
        suite = test_gen.generate(ch, analysis, mode="fallback")
        report = validator.validate(analysis, sol, suite)

        assert report.overall_status == "VALIDATED"
        assert report.execution_status == "passed"
        assert report.total_tests >= 4
        assert report.passed_tests == report.total_tests
        assert report.failed_tests == 0
        assert report.existing_tests_status == "passed"
        assert report.existing_tests_passed >= 3
        assert report.execution_mode == "unsafe_local_test_only"

    after_files = sorted(p.relative_to(ws.root_path).as_posix() for p in ws.root_path.rglob("*") if p.is_file())
    assert before_files == after_files


def test_validation_detects_failing_solution(tmp_path: Path):
    cfg = _make_config(tmp_path)
    ws = RepositoryManager(cfg).ingest_local_directory(cfg.sample_repo_dir, name="taskflow")
    analysis = RepositoryAnalyzer(cfg).analyze(ws)
    ch = ChallengeGenerator(cfg).generate(analysis, count=1, seed=42, mode="fallback")[0]

    broken_solution = ReferenceSolution(
        challenge_id=ch.id,
        explanation="Intentionally broken implementation",
        file_changes=[
            FileChange(
                path=ch.spec_metadata["target_file"],
                action="create",
                content="# broken module missing expected symbols\nVALUE = 1\n",
            )
        ],
        generation_mode="fallback",
    )
    suite = TestGenerator(cfg).generate(ch, analysis, mode="fallback")
    report = ValidationEngine(cfg).validate(analysis, broken_solution, suite)

    assert report.overall_status in {"FAILED", "ERROR"}
    assert report.execution_status in {"failed", "error"}


def test_benchmark_and_database_persistence(tmp_path: Path):
    cfg = _make_config(tmp_path)
    ws = RepositoryManager(cfg).ingest_local_directory(cfg.sample_repo_dir, name="taskflow")
    analysis = RepositoryAnalyzer(cfg).analyze(ws)

    runner = BenchmarkRunner(cfg)
    bench = runner.run(
        analysis,
        count=4,
        seed=42,
        mode="fallback",
        execute_validation=True,
        check_repeatability=True,
    )
    assert bench.generated_count == 4
    assert bench.unique_count == 4
    assert bench.diversity_score > 0.3
    assert bench.repeatability_verified is True
    assert bench.validation_pass_rate == 1.0
    assert Path(bench.json_path).is_file()
    assert Path(bench.csv_path).is_file()

    db = DatabaseManager(config=cfg)
    db.save_repository(ws, analysis)
    db.save_benchmark(bench)
    stats = db.get_dashboard_stats()
    assert stats["repositories_analyzed"] == 1
    assert len(db.list_benchmarks()) == 1
