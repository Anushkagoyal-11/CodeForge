"""Unit tests for ChallengeGenerator, SolutionGenerator, TestGenerator, and QualityEvaluator."""

from __future__ import annotations

import ast
from pathlib import Path

import pytest

from core.analyzer import RepositoryAnalyzer
from core.challenge_generator import ChallengeGenerator, GenerationError
from core.config import Config
from core.quality_evaluator import QualityEvaluator
from core.repository_manager import RepositoryManager
from core.solution_generator import SolutionGenerator, validate_relative_path
from core.test_generator import TestGenerator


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
    )


def test_deterministic_fallback_challenges_and_repeatability(tmp_path: Path):
    cfg = _make_config(tmp_path)
    ws = RepositoryManager(cfg).ingest_local_directory(cfg.sample_repo_dir, name="taskflow")
    analysis = RepositoryAnalyzer(cfg).analyze(ws)

    gen = ChallengeGenerator(cfg)
    run1 = gen.generate(analysis, count=3, seed=42, mode="auto")
    run2 = gen.generate(analysis, count=3, seed=42, mode="fallback")

    assert len(run1) == 3
    assert all(c.generation_mode == "fallback" for c in run1)
    assert len({c.title for c in run1}) == 3
    assert [c.title for c in run1] == [c.title for c in run2]
    assert [c.technical_requirements for c in run1] == [c.technical_requirements for c in run2]

    # Different repo_ids with the same seed must produce distinct challenge IDs (no DB collision)
    ws_other = RepositoryManager(cfg).ingest_local_directory(cfg.sample_repo_dir, name="taskflow-other")
    analysis_other = RepositoryAnalyzer(cfg).analyze(ws_other)
    run_other = gen.generate(analysis_other, count=3, seed=42, mode="fallback")
    assert set(c.id for c in run1).isdisjoint(set(c.id for c in run_other))


def test_llm_mode_requires_api_key(tmp_path: Path):
    cfg = _make_config(tmp_path)
    ws = RepositoryManager(cfg).ingest_local_directory(cfg.sample_repo_dir, name="taskflow")
    analysis = RepositoryAnalyzer(cfg).analyze(ws)

    gen = ChallengeGenerator(cfg)
    with pytest.raises(GenerationError, match="OPENAI_API_KEY"):
        gen.generate(analysis, count=3, mode="llm")


def test_solution_and_test_generation_produce_valid_python(tmp_path: Path):
    cfg = _make_config(tmp_path)
    ws = RepositoryManager(cfg).ingest_local_directory(cfg.sample_repo_dir, name="taskflow")
    analysis = RepositoryAnalyzer(cfg).analyze(ws)

    challenges = ChallengeGenerator(cfg).generate(analysis, count=3, seed=7, mode="fallback")
    sol_gen = SolutionGenerator(cfg)
    test_gen = TestGenerator(cfg)
    evaluator = QualityEvaluator()

    for ch in challenges:
        sol = sol_gen.generate(ch, analysis, mode="fallback")
        assert sol.file_changes
        for fc in sol.file_changes:
            ast.parse(fc.content, filename=fc.path)

        suite = test_gen.generate(ch, analysis, mode="fallback")
        ast.parse(suite.test_code, filename=suite.test_file_path)
        assert suite.test_count >= 4
        assert len(suite.categories_covered) >= 4

        quality = evaluator.evaluate(ch, analysis, solution=sol, test_suite=suite)
        assert 0.0 <= quality.total_score <= 100.0
        assert "reference_solution_validity" in quality.breakdown


def test_validate_relative_path_blocks_traversal():
    with pytest.raises(GenerationError):
        validate_relative_path("../escape.py")
    with pytest.raises(GenerationError):
        validate_relative_path("/etc/passwd")
    with pytest.raises(GenerationError):
        validate_relative_path(".env")
    assert validate_relative_path("taskflow/cache_layer.py") == "taskflow/cache_layer.py"
