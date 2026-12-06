"""Isolated automated test execution and validation engine."""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
import time
import xml.etree.ElementTree as ET
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from core.analyzer import RepositoryAnalysis
from core.config import Config, get_config, get_logger
from core.repository_manager import RepositoryManager
from core.solution_generator import ReferenceSolution, validate_relative_path
from core.test_generator import GeneratedTestSuite

logger = get_logger(__name__)

SENSITIVE_ENV_PREFIXES = ("OPENAI_", "AWS_", "GITHUB_", "ANTHROPIC_", "AZURE_", "GOOGLE_")


@dataclass
class TestCaseResult:
    """Result for an individual Pytest test case."""

    __test__ = False

    name: str
    classname: str
    status: str  # "passed" | "failed" | "error" | "skipped"
    duration_seconds: float = 0.0
    message: str = ""

    def to_dict(self) -> Dict[str, Any]:
        return {
            "name": self.name,
            "classname": self.classname,
            "status": self.status,
            "duration_seconds": self.duration_seconds,
            "message": self.message,
        }


@dataclass
class ValidationReport:
    """Complete execution and validation report for a challenge solution."""

    challenge_id: str
    total_tests: int
    passed_tests: int
    failed_tests: int
    skipped_tests: int = 0
    error_tests: int = 0
    existing_tests_total: int = 0
    existing_tests_passed: int = 0
    existing_tests_failed: int = 0
    existing_tests_status: str = "not_present"  # passed | failed | error | not_present
    execution_status: str = "passed"  # passed | failed | timeout | error
    overall_status: str = "VALIDATED"  # VALIDATED | FAILED | PARTIAL | ERROR
    execution_mode: str = "local_subprocess_non_sandboxed"
    sandbox_label: str = "Non-Sandboxed Local Subprocess (Docker unavailable)"
    duration_seconds: float = 0.0
    error_messages: List[str] = field(default_factory=list)
    raw_output: str = ""
    existing_tests_output: str = ""
    test_cases: List[TestCaseResult] = field(default_factory=list)
    created_at: str = field(default_factory=lambda: datetime.now(timezone.utc).isoformat())

    @property
    def pass_rate(self) -> float:
        if self.total_tests == 0:
            return 0.0
        return round((self.passed_tests / self.total_tests) * 100.0, 2)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "challenge_id": self.challenge_id,
            "total_tests": self.total_tests,
            "passed_tests": self.passed_tests,
            "failed_tests": self.failed_tests,
            "skipped_tests": self.skipped_tests,
            "error_tests": self.error_tests,
            "existing_tests_total": self.existing_tests_total,
            "existing_tests_passed": self.existing_tests_passed,
            "existing_tests_failed": self.existing_tests_failed,
            "existing_tests_status": self.existing_tests_status,
            "execution_status": self.execution_status,
            "overall_status": self.overall_status,
            "execution_mode": self.execution_mode,
            "sandbox_label": self.sandbox_label,
            "duration_seconds": round(self.duration_seconds, 3),
            "pass_rate": self.pass_rate,
            "error_messages": self.error_messages,
            "raw_output": self.raw_output,
            "existing_tests_output": self.existing_tests_output,
            "test_cases": [tc.to_dict() for tc in self.test_cases],
            "created_at": self.created_at,
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "ValidationReport":
        cases = [TestCaseResult(**tc) for tc in data.get("test_cases", [])]
        return cls(
            challenge_id=data["challenge_id"],
            total_tests=int(data.get("total_tests", 0)),
            passed_tests=int(data.get("passed_tests", 0)),
            failed_tests=int(data.get("failed_tests", 0)),
            skipped_tests=int(data.get("skipped_tests", 0)),
            error_tests=int(data.get("error_tests", 0)),
            existing_tests_total=int(data.get("existing_tests_total", 0)),
            existing_tests_passed=int(data.get("existing_tests_passed", 0)),
            existing_tests_failed=int(data.get("existing_tests_failed", 0)),
            existing_tests_status=data.get("existing_tests_status", "not_present"),
            execution_status=data.get("execution_status", "error"),
            overall_status=data.get("overall_status", "ERROR"),
            execution_mode=data.get("execution_mode", "local_subprocess_non_sandboxed"),
            sandbox_label=data.get("sandbox_label", "Non-Sandboxed Local Subprocess"),
            duration_seconds=float(data.get("duration_seconds", 0.0)),
            error_messages=list(data.get("error_messages", [])),
            raw_output=data.get("raw_output", ""),
            existing_tests_output=data.get("existing_tests_output", ""),
            test_cases=cases,
            created_at=data.get("created_at", datetime.now(timezone.utc).isoformat()),
        )


def is_docker_available() -> bool:
    """Return True only if the Docker CLI exists and the daemon responds."""
    docker_bin = shutil.which("docker")
    if not docker_bin:
        return False
    try:
        proc = subprocess.run(
            [docker_bin, "info"],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            timeout=3,
            check=False,
        )
        return proc.returncode == 0
    except Exception:
        return False


def _sanitized_subprocess_env(work_dir: Path) -> Dict[str, str]:
    """Create a minimal environment stripping host secrets from executed test code."""
    clean: Dict[str, str] = {}
    for key, val in os.environ.items():
        if key.upper().startswith(SENSITIVE_ENV_PREFIXES):
            continue
        if "KEY" in key.upper() or "SECRET" in key.upper() or "TOKEN" in key.upper():
            continue
        clean[key] = val
    clean["PYTHONPATH"] = str(work_dir)
    clean["PYTHONDONTWRITEBYTECODE"] = "1"
    return clean


def _parse_junit_xml(xml_path: Path) -> Tuple[int, int, int, int, int, List[TestCaseResult], List[str]]:
    """Parse pytest JUnit XML output into exact counts and per-case results."""
    if not xml_path.is_file():
        return 0, 0, 0, 0, 0, [], []

    try:
        tree = ET.parse(xml_path)
    except ET.ParseError as exc:
        return 0, 0, 0, 0, 0, [], [f"Failed to parse JUnit XML report: {exc}"]

    root = tree.getroot()
    cases: List[TestCaseResult] = []
    errors_list: List[str] = []
    total = passed = failed = skipped = errored = 0

    for tc in root.iter("testcase"):
        total += 1
        name = tc.attrib.get("name", "unknown")
        classname = tc.attrib.get("classname", "")
        duration = float(tc.attrib.get("time", "0") or 0.0)

        failure_node = tc.find("failure")
        error_node = tc.find("error")
        skipped_node = tc.find("skipped")

        if failure_node is not None:
            failed += 1
            msg = (failure_node.attrib.get("message") or failure_node.text or "").strip()
            errors_list.append(f"{name}: {msg[:400]}")
            cases.append(TestCaseResult(name, classname, "failed", duration, msg[:800]))
        elif error_node is not None:
            errored += 1
            msg = (error_node.attrib.get("message") or error_node.text or "").strip()
            errors_list.append(f"{name} (error): {msg[:400]}")
            cases.append(TestCaseResult(name, classname, "error", duration, msg[:800]))
        elif skipped_node is not None:
            skipped += 1
            msg = (skipped_node.attrib.get("message") or "").strip()
            cases.append(TestCaseResult(name, classname, "skipped", duration, msg[:300]))
        else:
            passed += 1
            cases.append(TestCaseResult(name, classname, "passed", duration))

    return total, passed, failed, skipped, errored, cases, errors_list


class ValidationEngine:
    """Applies reference implementations to isolated copies and validates via Pytest."""

    def __init__(self, config: Optional[Config] = None) -> None:
        self.config = config or get_config()

    def validate(
        self,
        analysis: RepositoryAnalysis,
        solution: ReferenceSolution,
        test_suite: GeneratedTestSuite,
    ) -> ValidationReport:
        """Run end-to-end isolated validation for a solution + generated test suite."""
        source_root = Path(analysis.root_path)
        work_dir: Optional[Path] = None
        start_time = time.perf_counter()

        use_docker = self.config.prefer_docker and is_docker_available()
        exec_mode = "docker_sandbox" if use_docker else "local_subprocess_non_sandboxed"
        sandbox_label = (
            f"Docker Isolated Container ({self.config.docker_image}, network=none)"
            if use_docker
            else "Non-Sandboxed Local Subprocess (Docker unavailable)"
        )

        try:
            work_dir = RepositoryManager.create_isolated_copy(source_root)
            self._apply_solution(work_dir, solution)
            test_rel = validate_relative_path(test_suite.test_file_path)
            test_abs = (work_dir / test_rel).resolve()
            test_abs.relative_to(work_dir.resolve())
            test_abs.parent.mkdir(parents=True, exist_ok=True)
            test_abs.write_text(test_suite.test_code, encoding="utf-8")

            # Run generated tests
            gen_junit = work_dir / ".codeforge_junit_generated.xml"
            gen_rc, gen_out, gen_timed_out = self._run_pytest(
                work_dir=work_dir,
                targets=[test_rel],
                junit_path=gen_junit,
                use_docker=use_docker,
            )

            total, passed, failed, skipped, errored, cases, err_msgs = _parse_junit_xml(gen_junit)

            if gen_timed_out:
                exec_status = "timeout"
                err_msgs.append(
                    f"Generated test execution timed out after {self.config.test_timeout_seconds}s."
                )
            elif total == 0 and gen_rc != 0:
                exec_status = "error"
                err_msgs.append(
                    f"Pytest exited with code {gen_rc} before completing tests (possible import or missing dependency error)."
                )
            elif failed > 0 or errored > 0 or gen_rc != 0:
                exec_status = "failed"
            else:
                exec_status = "passed"

            # Run existing repository tests (if any exist)
            existing_targets = [
                validate_relative_path(p)
                for p in analysis.test_files
                if p != test_rel and (work_dir / p).is_file()
            ]
            ex_total = ex_passed = ex_failed = 0
            ex_status = "not_present"
            ex_out = ""
            if existing_targets:
                ex_junit = work_dir / ".codeforge_junit_existing.xml"
                ex_rc, ex_out, ex_timed_out = self._run_pytest(
                    work_dir=work_dir,
                    targets=existing_targets,
                    junit_path=ex_junit,
                    use_docker=use_docker,
                )
                ex_total, ex_passed, ex_failed_only, _, ex_errored, _, ex_errs = _parse_junit_xml(
                    ex_junit
                )
                ex_failed = ex_failed_only + ex_errored
                if ex_timed_out:
                    ex_status = "error"
                    err_msgs.append("Existing repository tests timed out.")
                elif ex_total == 0 and ex_rc not in (0, 5):
                    ex_status = "error"
                    err_msgs.append(
                        f"Existing repository tests errored (exit code {ex_rc}): check missing dependencies."
                    )
                elif ex_failed > 0 or ex_rc not in (0, 5):
                    ex_status = "failed"
                    err_msgs.extend([f"[Existing] {m}" for m in ex_errs[:3]])
                else:
                    ex_status = "passed"

            # Determine overall status honestly
            if exec_status == "passed" and ex_status in {"passed", "not_present"}:
                overall = "VALIDATED"
            elif exec_status == "passed" and ex_status in {"failed", "error"}:
                overall = "PARTIAL"
            elif exec_status in {"timeout", "error"}:
                overall = "ERROR"
            else:
                overall = "FAILED"

            elapsed = time.perf_counter() - start_time
            report = ValidationReport(
                challenge_id=solution.challenge_id,
                total_tests=total,
                passed_tests=passed,
                failed_tests=failed + errored,
                skipped_tests=skipped,
                error_tests=errored,
                existing_tests_total=ex_total,
                existing_tests_passed=ex_passed,
                existing_tests_failed=ex_failed,
                existing_tests_status=ex_status,
                execution_status=exec_status,
                overall_status=overall,
                execution_mode=exec_mode,
                sandbox_label=sandbox_label,
                duration_seconds=elapsed,
                error_messages=err_msgs,
                raw_output=gen_out,
                existing_tests_output=ex_out,
                test_cases=cases,
            )
            logger.info(
                "Validation for %s: %s (%d/%d passed, existing=%s, mode=%s)",
                solution.challenge_id,
                overall,
                passed,
                total,
                ex_status,
                exec_mode,
            )
            return report
        except Exception as exc:
            elapsed = time.perf_counter() - start_time
            logger.exception("Validation crashed for %s", solution.challenge_id)
            return ValidationReport(
                challenge_id=solution.challenge_id,
                total_tests=0,
                passed_tests=0,
                failed_tests=0,
                execution_status="error",
                overall_status="ERROR",
                execution_mode=exec_mode,
                sandbox_label=sandbox_label,
                duration_seconds=elapsed,
                error_messages=[str(exc)],
            )
        finally:
            if work_dir and work_dir.exists():
                shutil.rmtree(work_dir, ignore_errors=True)

    @staticmethod
    def _apply_solution(work_dir: Path, solution: ReferenceSolution) -> None:
        root_resolved = work_dir.resolve()
        for change in solution.file_changes:
            rel = validate_relative_path(change.path)
            target = (work_dir / rel).resolve()
            target.relative_to(root_resolved)
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(change.content, encoding="utf-8")

    def _run_pytest(
        self,
        work_dir: Path,
        targets: List[str],
        junit_path: Path,
        use_docker: bool,
    ) -> Tuple[int, str, bool]:
        """Run pytest cleanly without invoking a shell."""
        if use_docker:
            cmd = [
                "docker",
                "run",
                "--rm",
                "--network=none",
                "--memory=512m",
                "--cpus=1",
                "-v",
                f"{work_dir.resolve()}:/workspace",
                "-w",
                "/workspace",
                "-e",
                "PYTHONPATH=/workspace",
                "-e",
                "PYTHONDONTWRITEBYTECODE=1",
                self.config.docker_image,
                "python",
                "-m",
                "pytest",
                "-v",
                "--tb=short",
                f"--junitxml=/workspace/{junit_path.name}",
                *targets,
            ]
            env = None
        else:
            cmd = [
                sys.executable,
                "-m",
                "pytest",
                "-v",
                "--tb=short",
                f"--junitxml={junit_path}",
                *targets,
            ]
            env = _sanitized_subprocess_env(work_dir)

        try:
            proc = subprocess.run(
                cmd,
                cwd=str(work_dir),
                env=env,
                capture_output=True,
                text=True,
                timeout=self.config.test_timeout_seconds,
                shell=False,
                check=False,
            )
            combined = (proc.stdout or "") + ("\n" + proc.stderr if proc.stderr else "")
            return proc.returncode, combined.strip(), False
        except subprocess.TimeoutExpired as exc:
            out = ""
            if exc.stdout:
                out += exc.stdout.decode("utf-8", errors="replace") if isinstance(exc.stdout, bytes) else str(exc.stdout)
            if exc.stderr:
                out += "\n" + (exc.stderr.decode("utf-8", errors="replace") if isinstance(exc.stderr, bytes) else str(exc.stderr))
            return -1, out.strip(), True
