"""Diversity, repeatability, and end-to-end validation benchmark engine."""

from __future__ import annotations

import csv
import hashlib
import json
import platform
import re
import time
import uuid
from collections import Counter
from dataclasses import dataclass, field
from datetime import datetime, timezone
from difflib import SequenceMatcher
from pathlib import Path
from typing import Any, Dict, List, Optional, Set, Tuple

from core.analyzer import RepositoryAnalysis
from core.challenge_generator import Challenge, ChallengeGenerator
from core.config import Config, get_config, get_logger
from core.quality_evaluator import QualityEvaluator
from core.solution_generator import SolutionGenerator
from core.test_generator import TestGenerator
from core.validator import ValidationEngine
from evaluation.mutation.mutator import MutationTester

logger = get_logger(__name__)

TOKEN_RE = re.compile(r"[a-z0-9_]+")


def compute_text_similarity(text_a: str, text_b: str) -> float:
    """Compute blended Jaccard + SequenceMatcher similarity in [0.0, 1.0]."""
    tokens_a = set(TOKEN_RE.findall(text_a.lower()))
    tokens_b = set(TOKEN_RE.findall(text_b.lower()))
    if not tokens_a and not tokens_b:
        return 1.0
    if not tokens_a or not tokens_b:
        return 0.0
    jaccard = len(tokens_a & tokens_b) / len(tokens_a | tokens_b)
    seq_ratio = SequenceMatcher(None, text_a.lower()[:800], text_b.lower()[:800]).ratio()
    return round(0.6 * jaccard + 0.4 * seq_ratio, 4)


def _challenge_signature_text(c: Challenge) -> str:
    return (
        f"{c.title} {c.problem_description} "
        f"{' '.join(c.technical_requirements)} {c.target_module} {c.archetype}"
    )


@dataclass
class BenchmarkItemRecord:
    """Per-challenge metrics captured during a benchmark run."""

    challenge_id: str
    title: str
    difficulty: str
    archetype: str
    target_module: str
    generation_mode: str
    solution_generated: bool
    tests_generated: bool
    total_tests: int
    passed_tests: int
    failed_tests: int
    validation_status: str
    quality_score: float
    duration_seconds: float

    def to_dict(self) -> Dict[str, Any]:
        return {
            "challenge_id": self.challenge_id,
            "title": self.title,
            "difficulty": self.difficulty,
            "archetype": self.archetype,
            "target_module": self.target_module,
            "generation_mode": self.generation_mode,
            "solution_generated": self.solution_generated,
            "tests_generated": self.tests_generated,
            "total_tests": self.total_tests,
            "passed_tests": self.passed_tests,
            "failed_tests": self.failed_tests,
            "validation_status": self.validation_status,
            "quality_score": round(self.quality_score, 1),
            "duration_seconds": round(self.duration_seconds, 3),
        }


@dataclass
class BenchmarkReport:
    """Aggregated diversity, repeatability, and validation benchmark results."""

    benchmark_id: str
    repo_id: str
    repo_name: str
    seed: int
    mode: str
    requested_count: int
    generated_count: int
    similarity_threshold: float
    diversity_score: float  # 0.0 - 1.0 (higher = more diverse)
    avg_pairwise_similarity: float
    duplicate_pairs: List[Dict[str, Any]]
    unique_count: int
    repeatability_verified: bool
    repeatability_match_rate: float
    solution_success_rate: float
    validation_pass_rate: float
    test_pass_rate: float
    avg_quality_score: float
    difficulty_distribution: Dict[str, int]
    file_coverage_ratio: float
    total_duration_seconds: float
    repo_url: str = ""
    base_commit: str = ""
    model_name: str = ""
    prompt_version: str = "v2.0"
    accepted_count: int = 0
    rejected_count: int = 0
    mutation_score: Optional[float] = None
    generation_latency_ms: float = 0.0
    artifact_hashes: Dict[str, str] = field(default_factory=dict)
    dependency_versions: Dict[str, str] = field(default_factory=dict)
    config_snapshot: Dict[str, Any] = field(default_factory=dict)
    items: List[BenchmarkItemRecord] = field(default_factory=list)
    pairwise_matrix: List[List[float]] = field(default_factory=list)
    json_path: str = ""
    csv_path: str = ""
    created_at: str = field(default_factory=lambda: datetime.now(timezone.utc).isoformat())

    def to_dict(self) -> Dict[str, Any]:
        return {
            "benchmark_id": self.benchmark_id,
            "repo_id": self.repo_id,
            "repo_name": self.repo_name,
            "repo_url": self.repo_url,
            "base_commit": self.base_commit,
            "seed": self.seed,
            "mode": self.mode,
            "model_name": self.model_name,
            "prompt_version": self.prompt_version,
            "requested_count": self.requested_count,
            "generated_count": self.generated_count,
            "accepted_count": self.accepted_count,
            "rejected_count": self.rejected_count,
            "similarity_threshold": self.similarity_threshold,
            "diversity_score": round(self.diversity_score, 4),
            "avg_pairwise_similarity": round(self.avg_pairwise_similarity, 4),
            "duplicate_pairs": self.duplicate_pairs,
            "unique_count": self.unique_count,
            "repeatability_verified": self.repeatability_verified,
            "repeatability_match_rate": round(self.repeatability_match_rate, 4),
            "solution_success_rate": round(self.solution_success_rate, 4),
            "validation_pass_rate": round(self.validation_pass_rate, 4),
            "test_pass_rate": round(self.test_pass_rate, 4),
            "avg_quality_score": round(self.avg_quality_score, 2),
            "mutation_score": round(self.mutation_score, 2) if self.mutation_score is not None else None,
            "generation_latency_ms": round(self.generation_latency_ms, 2),
            "difficulty_distribution": self.difficulty_distribution,
            "file_coverage_ratio": round(self.file_coverage_ratio, 4),
            "total_duration_seconds": round(self.total_duration_seconds, 3),
            "artifact_hashes": self.artifact_hashes,
            "dependency_versions": self.dependency_versions,
            "config_snapshot": self.config_snapshot,
            "items": [item.to_dict() for item in self.items],
            "pairwise_matrix": self.pairwise_matrix,
            "json_path": self.json_path,
            "csv_path": self.csv_path,
            "created_at": self.created_at,
        }


class BenchmarkRunner:
    """Executes diversity, repeatability, and validation experiments on a repository."""

    def __init__(self, config: Optional[Config] = None) -> None:
        self.config = config or get_config()
        self.challenge_gen = ChallengeGenerator(self.config)
        self.solution_gen = SolutionGenerator(self.config)
        self.test_gen = TestGenerator(self.config)
        self.validator = ValidationEngine(self.config)
        self.evaluator = QualityEvaluator()
        self.mutator = MutationTester(self.config)

    def run(
        self,
        analysis: RepositoryAnalysis,
        count: int = 5,
        seed: int = 42,
        mode: str = "auto",
        similarity_threshold: float = 0.65,
        execute_validation: bool = True,
        check_repeatability: bool = True,
        repo_url: str = "",
    ) -> BenchmarkReport:
        start = time.perf_counter()
        bench_id = f"bench-{uuid.uuid4().hex[:8]}"

        gen_start = time.perf_counter()
        challenges = self.challenge_gen.generate(
            analysis=analysis,
            count=count,
            seed=seed,
            mode=mode,
        )
        gen_latency_ms = (time.perf_counter() - gen_start) * 1000.0

        # Pairwise similarity & duplicate detection
        n = len(challenges)
        matrix: List[List[float]] = [[1.0 if i == j else 0.0 for j in range(n)] for i in range(n)]
        pair_sims: List[float] = []
        duplicate_pairs: List[Dict[str, Any]] = []
        duplicate_indices: Set[int] = set()

        sigs = [_challenge_signature_text(c) for c in challenges]
        for i in range(n):
            for j in range(i + 1, n):
                sim = compute_text_similarity(sigs[i], sigs[j])
                matrix[i][j] = sim
                matrix[j][i] = sim
                pair_sims.append(sim)
                if sim >= similarity_threshold:
                    duplicate_indices.add(j)
                    duplicate_pairs.append(
                        {
                            "challenge_a": challenges[i].id,
                            "title_a": challenges[i].title,
                            "challenge_b": challenges[j].id,
                            "title_b": challenges[j].title,
                            "similarity": sim,
                        }
                    )

        avg_sim = sum(pair_sims) / len(pair_sims) if pair_sims else 0.0
        diversity = max(0.0, round(1.0 - avg_sim, 4))
        unique_count = max(0, n - len(duplicate_indices))

        # Repeatability verification with the exact same seed & mode
        repeat_match_rate = 0.0
        repeat_verified = False
        if check_repeatability:
            repeat_mode = challenges[0].generation_mode if challenges else mode
            repeat_challenges = self.challenge_gen.generate(
                analysis=analysis,
                count=count,
                seed=seed,
                mode=repeat_mode,
            )
            matches = 0
            for c1, c2 in zip(challenges, repeat_challenges):
                if c1.title == c2.title and c1.technical_requirements == c2.technical_requirements:
                    matches += 1
            repeat_match_rate = matches / len(challenges) if challenges else 0.0
            repeat_verified = repeat_match_rate >= 0.99

        # Execute solution + test + validation per challenge
        records: List[BenchmarkItemRecord] = []
        sol_success = 0
        validated_success = 0
        total_tests_all = 0
        passed_tests_all = 0
        quality_scores: List[float] = []
        targeted_files: Set[str] = set()
        artifact_hashes: Dict[str, str] = {}
        mutation_scores: List[float] = []
        accepted_count = 0
        rejected_count = 0

        for c in challenges:
            ver = c.spec_metadata.get("verification", {})
            if ver.get("accepted", True):
                accepted_count += 1
            else:
                rejected_count += 1
            c_start = time.perf_counter()
            targeted_files.update(c.relevant_files)
            solution = None
            test_suite = None
            validation = None
            sol_ok = False
            test_ok = False

            try:
                solution = self.solution_gen.generate(c, analysis, mode=c.generation_mode)
                sol_ok = True
                sol_success += 1
            except Exception as exc:
                logger.warning("Benchmark solution failed for %s: %s", c.id, exc)

            try:
                target_files = [fc.path for fc in solution.file_changes] if solution else c.relevant_files
                test_suite = self.test_gen.generate(
                    c, analysis, target_files=target_files, mode=c.generation_mode
                )
                test_ok = True
            except Exception as exc:
                logger.warning("Benchmark test generation failed for %s: %s", c.id, exc)

            blob = json.dumps(
                {
                    "challenge": c.to_dict(),
                    "solution": solution.to_dict() if solution else None,
                    "tests": test_suite.test_code if test_suite else None,
                },
                sort_keys=True,
            )
            artifact_hashes[c.id] = hashlib.sha256(blob.encode("utf-8")).hexdigest()[:16]

            if execute_validation and solution is not None and test_suite is not None:
                validation = self.validator.validate(analysis, solution, test_suite)
                if validation.overall_status == "VALIDATED":
                    validated_success += 1
                    mut_rep = self.mutator.run(analysis, solution, test_suite, max_mutants=3)
                    if mut_rep.status == "completed":
                        mutation_scores.append(mut_rep.mutation_score)
                total_tests_all += validation.total_tests
                passed_tests_all += validation.passed_tests
                val_status = validation.overall_status
                t_tot = validation.total_tests
                t_pass = validation.passed_tests
                t_fail = validation.failed_tests
            else:
                val_status = "SKIPPED" if not execute_validation else "ERROR"
                t_tot = t_pass = t_fail = 0

            q_report = self.evaluator.evaluate(c, analysis, solution, test_suite, validation)
            quality_scores.append(q_report.total_score)

            records.append(
                BenchmarkItemRecord(
                    challenge_id=c.id,
                    title=c.title,
                    difficulty=c.difficulty_level,
                    archetype=c.archetype,
                    target_module=c.target_module,
                    generation_mode=c.generation_mode,
                    solution_generated=sol_ok,
                    tests_generated=test_ok,
                    total_tests=t_tot,
                    passed_tests=t_pass,
                    failed_tests=t_fail,
                    validation_status=val_status,
                    quality_score=q_report.total_score,
                    duration_seconds=time.perf_counter() - c_start,
                )
            )

        diff_dist = dict(Counter(c.difficulty_level for c in challenges))
        non_test_paths = {m.path for m in analysis.non_test_modules()}
        file_cov = (
            len(targeted_files & non_test_paths) / len(non_test_paths)
            if non_test_paths
            else 0.0
        )

        report = BenchmarkReport(
            benchmark_id=bench_id,
            repo_id=analysis.repo_id,
            repo_name=analysis.repo_name,
            repo_url=repo_url,
            base_commit=analysis.commit_hash,
            seed=seed,
            mode=challenges[0].generation_mode if challenges else mode,
            model_name=self.config.openai_model if (challenges and challenges[0].generation_mode == "llm") else "deterministic-ast-v2",
            prompt_version=self.config.prompt_version,
            requested_count=count,
            generated_count=n,
            accepted_count=accepted_count,
            rejected_count=rejected_count,
            similarity_threshold=similarity_threshold,
            diversity_score=diversity,
            avg_pairwise_similarity=avg_sim,
            duplicate_pairs=duplicate_pairs,
            unique_count=unique_count,
            repeatability_verified=repeat_verified,
            repeatability_match_rate=repeat_match_rate,
            solution_success_rate=(sol_success / n) if n else 0.0,
            validation_pass_rate=(validated_success / n) if (n and execute_validation) else 0.0,
            test_pass_rate=(passed_tests_all / total_tests_all) if total_tests_all else 0.0,
            avg_quality_score=(sum(quality_scores) / len(quality_scores)) if quality_scores else 0.0,
            mutation_score=(sum(mutation_scores) / len(mutation_scores)) if mutation_scores else None,
            generation_latency_ms=gen_latency_ms,
            difficulty_distribution=diff_dist,
            file_coverage_ratio=file_cov,
            total_duration_seconds=time.perf_counter() - start,
            artifact_hashes=artifact_hashes,
            dependency_versions={"python": platform.python_version()},
            config_snapshot={
                "prefer_docker": self.config.prefer_docker,
                "docker_image": self.config.docker_image,
                "similarity_threshold": similarity_threshold,
                "execute_validation": execute_validation,
            },
            items=records,
            pairwise_matrix=matrix,
        )

        json_path, csv_path = self._export_report(report)
        report.json_path = str(json_path)
        report.csv_path = str(csv_path)
        # Re-write JSON so json_path & csv_path are recorded inside it
        json_path.write_text(json.dumps(report.to_dict(), indent=2), encoding="utf-8")
        return report

    def _export_report(self, report: BenchmarkReport) -> Tuple[Path, Path]:
        reports_dir = self.config.reports_dir
        reports_dir.mkdir(parents=True, exist_ok=True)
        json_path = reports_dir / f"{report.benchmark_id}.json"
        csv_path = reports_dir / f"{report.benchmark_id}.csv"

        json_path.write_text(json.dumps(report.to_dict(), indent=2), encoding="utf-8")

        fieldnames = [
            "challenge_id",
            "title",
            "difficulty",
            "archetype",
            "target_module",
            "generation_mode",
            "solution_generated",
            "tests_generated",
            "total_tests",
            "passed_tests",
            "failed_tests",
            "validation_status",
            "quality_score",
            "duration_seconds",
        ]
        with open(csv_path, "w", newline="", encoding="utf-8") as fh:
            writer = csv.DictWriter(fh, fieldnames=fieldnames)
            writer.writeheader()
            for item in report.items:
                writer.writerow(item.to_dict())

        return json_path, csv_path
