"""SQLite persistence layer for repositories, challenges, solutions, tests, validations, and benchmarks."""

from __future__ import annotations

import json
import shutil
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, Iterator, List, Optional, Tuple

from core.analyzer import RepositoryAnalysis
from core.benchmark import BenchmarkReport
from core.challenge_generator import Challenge
from core.config import Config, get_config, get_logger
from core.quality_evaluator import QualityReport
from core.repository_manager import RepositoryWorkspace
from core.solution_generator import ReferenceSolution
from core.test_generator import GeneratedTestSuite
from core.validator import ValidationReport

logger = get_logger(__name__)


class DatabaseManager:
    """Thread-safe SQLite store and JSON challenge exporter."""

    def __init__(self, db_path: Optional[Path] = None, config: Optional[Config] = None) -> None:
        self.config = config or get_config()
        self.db_path = Path(db_path) if db_path else self.config.db_path
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._init_schema()

    @contextmanager
    def _connect(self) -> Iterator[sqlite3.Connection]:
        conn = sqlite3.connect(str(self.db_path), timeout=15.0)
        conn.row_factory = sqlite3.Row
        try:
            yield conn
            conn.commit()
        finally:
            conn.close()

    def _init_schema(self) -> None:
        with self._connect() as conn:
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS repositories (
                    repo_id TEXT PRIMARY KEY,
                    name TEXT NOT NULL,
                    source_type TEXT NOT NULL,
                    source_value TEXT NOT NULL,
                    primary_language TEXT NOT NULL,
                    total_files INTEGER NOT NULL,
                    total_lines INTEGER NOT NULL,
                    analysis_json TEXT NOT NULL,
                    created_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS challenges (
                    challenge_id TEXT PRIMARY KEY,
                    repo_id TEXT NOT NULL,
                    title TEXT NOT NULL,
                    difficulty TEXT NOT NULL,
                    generation_mode TEXT NOT NULL,
                    challenge_json TEXT NOT NULL,
                    quality_json TEXT,
                    created_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS solutions (
                    challenge_id TEXT PRIMARY KEY,
                    generation_mode TEXT NOT NULL,
                    solution_json TEXT NOT NULL,
                    created_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS test_suites (
                    challenge_id TEXT PRIMARY KEY,
                    test_count INTEGER NOT NULL,
                    generation_mode TEXT NOT NULL,
                    test_suite_json TEXT NOT NULL,
                    created_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS validations (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    challenge_id TEXT NOT NULL,
                    overall_status TEXT NOT NULL,
                    execution_mode TEXT NOT NULL,
                    total_tests INTEGER NOT NULL,
                    passed_tests INTEGER NOT NULL,
                    failed_tests INTEGER NOT NULL,
                    report_json TEXT NOT NULL,
                    created_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS benchmarks (
                    benchmark_id TEXT PRIMARY KEY,
                    repo_id TEXT NOT NULL,
                    repo_name TEXT NOT NULL,
                    seed INTEGER NOT NULL,
                    mode TEXT NOT NULL,
                    diversity_score REAL NOT NULL,
                    validation_pass_rate REAL NOT NULL,
                    avg_quality_score REAL NOT NULL,
                    report_json TEXT NOT NULL,
                    created_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS schema_migrations (
                    version INTEGER PRIMARY KEY,
                    applied_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS embedding_cache (
                    repo_id TEXT NOT NULL,
                    file_path TEXT NOT NULL,
                    symbol_name TEXT NOT NULL,
                    content_hash TEXT NOT NULL,
                    vector_json TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    PRIMARY KEY (repo_id, file_path, symbol_name, content_hash)
                );

                CREATE TABLE IF NOT EXISTS tutor_messages (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    repo_id TEXT NOT NULL,
                    role TEXT NOT NULL,
                    content TEXT NOT NULL,
                    metadata_json TEXT,
                    created_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS learning_progress (
                    repo_id TEXT PRIMARY KEY,
                    completed_stages_json TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS mutations (
                    challenge_id TEXT PRIMARY KEY,
                    status TEXT NOT NULL,
                    mutants_total INTEGER NOT NULL,
                    mutants_killed INTEGER NOT NULL,
                    mutation_score REAL NOT NULL,
                    report_json TEXT NOT NULL,
                    created_at TEXT NOT NULL
                );
                """
            )
            self._run_migrations(conn)

    @staticmethod
    def _run_migrations(conn: sqlite3.Connection) -> None:
        applied = {
            row["version"]
            for row in conn.execute("SELECT version FROM schema_migrations").fetchall()
        }
        if 1 not in applied:
            cols = {
                row["name"]
                for row in conn.execute("PRAGMA table_info(repositories)").fetchall()
            }
            if "commit_hash" not in cols:
                conn.execute("ALTER TABLE repositories ADD COLUMN commit_hash TEXT NOT NULL DEFAULT ''")
            conn.execute(
                "INSERT INTO schema_migrations (version, applied_at) VALUES (1, ?)",
                (datetime.now(timezone.utc).isoformat(),),
            )

    def save_repository(
        self, workspace: RepositoryWorkspace, analysis: RepositoryAnalysis
    ) -> None:
        with self._connect() as conn:
            conn.execute(
                """
                INSERT OR REPLACE INTO repositories
                (repo_id, name, source_type, source_value, primary_language, total_files, total_lines, analysis_json, created_at, commit_hash)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    workspace.repo_id,
                    workspace.name,
                    workspace.source_type,
                    workspace.source_value,
                    analysis.primary_language,
                    analysis.total_files,
                    analysis.total_lines,
                    json.dumps(analysis.to_dict()),
                    workspace.created_at,
                    workspace.commit_hash or analysis.commit_hash,
                ),
            )

    def list_repositories(self, limit: int = 30) -> List[Dict[str, Any]]:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT * FROM repositories ORDER BY created_at DESC LIMIT ?", (limit,)
            ).fetchall()
        return [dict(r) for r in rows]

    def get_analysis(self, repo_id: str) -> Optional[RepositoryAnalysis]:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT analysis_json FROM repositories WHERE repo_id = ?", (repo_id,)
            ).fetchone()
        if not row:
            return None
        return RepositoryAnalysis.from_dict(json.loads(row["analysis_json"]))

    def save_challenge(
        self, challenge: Challenge, quality: Optional[QualityReport] = None
    ) -> None:
        with self._connect() as conn:
            conn.execute(
                """
                INSERT OR REPLACE INTO challenges
                (challenge_id, repo_id, title, difficulty, generation_mode, challenge_json, quality_json, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    challenge.id,
                    challenge.repo_id,
                    challenge.title,
                    challenge.difficulty_level,
                    challenge.generation_mode,
                    json.dumps(challenge.to_dict()),
                    json.dumps(quality.to_dict()) if quality else None,
                    challenge.created_at,
                ),
            )
        self._export_challenge_json(challenge, quality=quality)

    def update_challenge_quality(self, challenge_id: str, quality: QualityReport) -> None:
        with self._connect() as conn:
            conn.execute(
                "UPDATE challenges SET quality_json = ? WHERE challenge_id = ?",
                (json.dumps(quality.to_dict()), challenge_id),
            )
        ch = self.get_challenge(challenge_id)
        if ch:
            self._export_challenge_json(ch, quality=quality)

    def _export_challenge_json(
        self, challenge: Challenge, quality: Optional[QualityReport] = None
    ) -> None:
        out_dir = self.config.challenges_dir
        out_dir.mkdir(parents=True, exist_ok=True)
        payload = {"challenge": challenge.to_dict()}
        if quality is not None:
            payload["quality"] = quality.to_dict()
        (out_dir / f"{challenge.id}.json").write_text(
            json.dumps(payload, indent=2), encoding="utf-8"
        )

    def count_challenges(self, repo_id: Optional[str] = None) -> int:
        with self._connect() as conn:
            if repo_id:
                return int(
                    conn.execute(
                        "SELECT COUNT(*) FROM challenges WHERE repo_id = ?", (repo_id,)
                    ).fetchone()[0]
                )
            return int(conn.execute("SELECT COUNT(*) FROM challenges").fetchone()[0])

    def list_challenges(
        self, repo_id: Optional[str] = None, limit: int = 100, offset: int = 0
    ) -> List[Dict[str, Any]]:
        with self._connect() as conn:
            if repo_id:
                rows = conn.execute(
                    "SELECT * FROM challenges WHERE repo_id = ? ORDER BY created_at DESC LIMIT ? OFFSET ?",
                    (repo_id, limit, offset),
                ).fetchall()
            else:
                rows = conn.execute(
                    "SELECT * FROM challenges ORDER BY created_at DESC LIMIT ? OFFSET ?",
                    (limit, offset),
                ).fetchall()
        results: List[Dict[str, Any]] = []
        for r in rows:
            item = dict(r)
            item["challenge"] = Challenge.from_dict(json.loads(r["challenge_json"]))
            item["quality"] = (
                QualityReport.from_dict(json.loads(r["quality_json"]))
                if r["quality_json"]
                else None
            )
            results.append(item)
        return results

    def get_challenge(self, challenge_id: str) -> Optional[Challenge]:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT challenge_json FROM challenges WHERE challenge_id = ?", (challenge_id,)
            ).fetchone()
        if not row:
            return None
        return Challenge.from_dict(json.loads(row["challenge_json"]))

    def save_solution(self, solution: ReferenceSolution) -> None:
        with self._connect() as conn:
            conn.execute(
                """
                INSERT OR REPLACE INTO solutions
                (challenge_id, generation_mode, solution_json, created_at)
                VALUES (?, ?, ?, ?)
                """,
                (
                    solution.challenge_id,
                    solution.generation_mode,
                    json.dumps(solution.to_dict()),
                    solution.created_at,
                ),
            )

    def get_solution(self, challenge_id: str) -> Optional[ReferenceSolution]:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT solution_json FROM solutions WHERE challenge_id = ?", (challenge_id,)
            ).fetchone()
        if not row:
            return None
        return ReferenceSolution.from_dict(json.loads(row["solution_json"]))

    def save_test_suite(self, suite: GeneratedTestSuite) -> None:
        with self._connect() as conn:
            conn.execute(
                """
                INSERT OR REPLACE INTO test_suites
                (challenge_id, test_count, generation_mode, test_suite_json, created_at)
                VALUES (?, ?, ?, ?, ?)
                """,
                (
                    suite.challenge_id,
                    suite.test_count,
                    suite.generation_mode,
                    json.dumps(suite.to_dict()),
                    suite.created_at,
                ),
            )

    def get_test_suite(self, challenge_id: str) -> Optional[GeneratedTestSuite]:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT test_suite_json FROM test_suites WHERE challenge_id = ?", (challenge_id,)
            ).fetchone()
        if not row:
            return None
        return GeneratedTestSuite.from_dict(json.loads(row["test_suite_json"]))

    def save_validation(self, report: ValidationReport) -> None:
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO validations
                (challenge_id, overall_status, execution_mode, total_tests, passed_tests, failed_tests, report_json, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    report.challenge_id,
                    report.overall_status,
                    report.execution_mode,
                    report.total_tests,
                    report.passed_tests,
                    report.failed_tests,
                    json.dumps(report.to_dict()),
                    report.created_at,
                ),
            )

    def get_latest_validation(self, challenge_id: str) -> Optional[ValidationReport]:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT report_json FROM validations WHERE challenge_id = ? ORDER BY id DESC LIMIT 1",
                (challenge_id,),
            ).fetchone()
        if not row:
            return None
        return ValidationReport.from_dict(json.loads(row["report_json"]))

    def list_validations(self, limit: int = 20) -> List[Dict[str, Any]]:
        with self._connect() as conn:
            rows = conn.execute(
                """
                SELECT v.*, c.title AS challenge_title
                FROM validations v
                LEFT JOIN challenges c ON c.challenge_id = v.challenge_id
                ORDER BY v.id DESC LIMIT ?
                """,
                (limit,),
            ).fetchall()
        out: List[Dict[str, Any]] = []
        for r in rows:
            item = dict(r)
            item["report"] = ValidationReport.from_dict(json.loads(r["report_json"]))
            out.append(item)
        return out

    def save_benchmark(self, report: BenchmarkReport) -> None:
        with self._connect() as conn:
            conn.execute(
                """
                INSERT OR REPLACE INTO benchmarks
                (benchmark_id, repo_id, repo_name, seed, mode, diversity_score, validation_pass_rate, avg_quality_score, report_json, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    report.benchmark_id,
                    report.repo_id,
                    report.repo_name,
                    report.seed,
                    report.mode,
                    report.diversity_score,
                    report.validation_pass_rate,
                    report.avg_quality_score,
                    json.dumps(report.to_dict()),
                    report.created_at,
                ),
            )

    def list_benchmarks(self, limit: int = 20) -> List[Dict[str, Any]]:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT * FROM benchmarks ORDER BY created_at DESC LIMIT ?", (limit,)
            ).fetchall()
        results: List[Dict[str, Any]] = []
        for r in rows:
            item = dict(r)
            item["data"] = json.loads(r["report_json"])
            results.append(item)
        return results

    def get_dashboard_stats(self) -> Dict[str, Any]:
        with self._connect() as conn:
            repos_count = conn.execute("SELECT COUNT(*) FROM repositories").fetchone()[0]
            challenges_count = conn.execute("SELECT COUNT(*) FROM challenges").fetchone()[0]
            validated_count = conn.execute(
                "SELECT COUNT(DISTINCT challenge_id) FROM validations WHERE overall_status = 'VALIDATED'"
            ).fetchone()[0]
            totals = conn.execute(
                """
                SELECT COALESCE(SUM(total_tests), 0) AS total_t, COALESCE(SUM(passed_tests), 0) AS passed_t
                FROM validations
                WHERE id IN (SELECT MAX(id) FROM validations GROUP BY challenge_id)
                """
            ).fetchone()
        total_t = totals["total_t"] or 0
        passed_t = totals["passed_t"] or 0
        pass_rate = round((passed_t / total_t) * 100.0, 1) if total_t > 0 else 0.0
        return {
            "repositories_analyzed": repos_count,
            "challenges_generated": challenges_count,
            "validated_solutions": validated_count,
            "test_pass_rate": pass_rate,
            "total_tests_executed": total_t,
            "total_tests_passed": passed_t,
        }

    def get_cached_embedding(
        self, repo_id: str, file_path: str, symbol_name: str, content_hash: str
    ) -> Optional[List[float]]:
        with self._connect() as conn:
            row = conn.execute(
                """
                SELECT vector_json FROM embedding_cache
                WHERE repo_id = ? AND file_path = ? AND symbol_name = ? AND content_hash = ?
                """,
                (repo_id, file_path, symbol_name, content_hash),
            ).fetchone()
        return json.loads(row["vector_json"]) if row else None

    def save_cached_embedding(
        self,
        repo_id: str,
        file_path: str,
        symbol_name: str,
        content_hash: str,
        vector: List[float],
    ) -> None:
        with self._connect() as conn:
            conn.execute(
                """
                INSERT OR REPLACE INTO embedding_cache
                (repo_id, file_path, symbol_name, content_hash, vector_json, created_at)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (
                    repo_id,
                    file_path,
                    symbol_name,
                    content_hash,
                    json.dumps(vector),
                    datetime.now(timezone.utc).isoformat(),
                ),
            )

    def save_tutor_message(
        self,
        repo_id: str,
        role: str,
        content: str,
        metadata: Optional[Dict[str, Any]] = None,
    ) -> None:
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO tutor_messages (repo_id, role, content, metadata_json, created_at)
                VALUES (?, ?, ?, ?, ?)
                """,
                (
                    repo_id,
                    role,
                    content,
                    json.dumps(metadata or {}),
                    datetime.now(timezone.utc).isoformat(),
                ),
            )

    def list_tutor_messages(self, repo_id: str, limit: int = 50) -> List[Dict[str, Any]]:
        with self._connect() as conn:
            rows = conn.execute(
                """
                SELECT id, repo_id, role, content, metadata_json, created_at
                FROM tutor_messages WHERE repo_id = ? ORDER BY id ASC LIMIT ?
                """,
                (repo_id, limit),
            ).fetchall()
        out: List[Dict[str, Any]] = []
        for r in rows:
            item = dict(r)
            item["metadata"] = json.loads(r["metadata_json"]) if r["metadata_json"] else {}
            out.append(item)
        return out

    def get_learning_progress(self, repo_id: str) -> List[int]:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT completed_stages_json FROM learning_progress WHERE repo_id = ?",
                (repo_id,),
            ).fetchone()
        return list(json.loads(row["completed_stages_json"])) if row else []

    def save_learning_progress(self, repo_id: str, completed_stages: List[int]) -> None:
        with self._connect() as conn:
            conn.execute(
                """
                INSERT OR REPLACE INTO learning_progress (repo_id, completed_stages_json, updated_at)
                VALUES (?, ?, ?)
                """,
                (
                    repo_id,
                    json.dumps(sorted(set(int(x) for x in completed_stages))),
                    datetime.now(timezone.utc).isoformat(),
                ),
            )

    def save_mutation(self, report: Dict[str, Any]) -> None:
        with self._connect() as conn:
            conn.execute(
                """
                INSERT OR REPLACE INTO mutations
                (challenge_id, status, mutants_total, mutants_killed, mutation_score, report_json, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    report["challenge_id"],
                    report["status"],
                    int(report.get("mutants_total", 0)),
                    int(report.get("mutants_killed", 0)),
                    float(report.get("mutation_score", 0.0)),
                    json.dumps(report),
                    datetime.now(timezone.utc).isoformat(),
                ),
            )

    def get_mutation(self, challenge_id: str) -> Optional[Dict[str, Any]]:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT report_json FROM mutations WHERE challenge_id = ?",
                (challenge_id,),
            ).fetchone()
        return json.loads(row["report_json"]) if row else None

    def cleanup_old_artifacts(self, keep_latest_repos: int = 8) -> Dict[str, int]:
        """Retention policy pruning older ingested repository directories on disk."""
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT repo_id FROM repositories ORDER BY created_at DESC"
            ).fetchall()
        keep_ids = {r["repo_id"] for r in rows[:keep_latest_repos]}
        removed_dirs = 0
        if self.config.repos_dir.is_dir():
            for child in self.config.repos_dir.iterdir():
                if child.is_dir() and child.name not in keep_ids:
                    shutil.rmtree(child, ignore_errors=True)
                    removed_dirs += 1
        return {"kept_repos": len(keep_ids), "removed_snapshot_dirs": removed_dirs}
