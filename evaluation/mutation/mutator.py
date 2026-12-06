"""AST-based mutation testing to verify generated test suites detect regressions."""

from __future__ import annotations

import ast
import copy
import shutil
import subprocess
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional

from core.analyzer import RepositoryAnalysis
from core.config import Config, get_config
from core.repository_manager import RepositoryManager
from core.solution_generator import ReferenceSolution, validate_relative_path
from core.test_generator import GeneratedTestSuite
from infrastructure.sandbox.docker_runner import build_docker_pytest_command, is_docker_available


@dataclass
class MutantResult:
    mutant_id: str
    file_path: str
    description: str
    line: int
    status: str  # "killed" | "survived" | "error" | "timeout"

    def to_dict(self) -> Dict[str, Any]:
        return {
            "mutant_id": self.mutant_id,
            "file_path": self.file_path,
            "description": self.description,
            "line": self.line,
            "status": self.status,
        }


@dataclass
class MutationReport:
    challenge_id: str
    status: str  # "completed" | "sandbox_unavailable" | "skipped"
    mutants_total: int = 0
    mutants_killed: int = 0
    mutants_survived: int = 0
    mutation_score: float = 0.0
    execution_mode: str = "sandbox_unavailable"
    message: str = ""
    mutants: List[MutantResult] = field(default_factory=list)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "challenge_id": self.challenge_id,
            "status": self.status,
            "mutants_total": self.mutants_total,
            "mutants_killed": self.mutants_killed,
            "mutants_survived": self.mutants_survived,
            "mutation_score": round(self.mutation_score, 2),
            "execution_mode": self.execution_mode,
            "message": self.message,
            "mutants": [m.to_dict() for m in self.mutants],
        }


def generate_ast_mutants(source: str, max_mutants: int = 6) -> List[Dict[str, Any]]:
    """Generate distinct single-point AST mutants for Python source code."""
    try:
        tree = ast.parse(source)
    except SyntaxError:
        return []

    specs: List[Dict[str, Any]] = []

    for node in ast.walk(tree):
        if len(specs) >= max_mutants * 3:
            break
        if isinstance(node, ast.Compare) and len(node.ops) == 1:
            op = node.ops[0]
            lineno = getattr(node, "lineno", 0)
            if isinstance(op, ast.Eq):
                specs.append({"lineno": lineno, "kind": "cmp_eq", "desc": f"Flip '==' to '!=' at line {lineno}"})
            elif isinstance(op, ast.LtE):
                specs.append({"lineno": lineno, "kind": "cmp_lte", "desc": f"Alter '<=' to '>' at line {lineno}"})
            elif isinstance(op, ast.GtE):
                specs.append({"lineno": lineno, "kind": "cmp_gte", "desc": f"Alter '>=' to '<' at line {lineno}"})
            elif isinstance(op, ast.Lt):
                specs.append({"lineno": lineno, "kind": "cmp_lt", "desc": f"Alter '<' to '>=' at line {lineno}"})
            elif isinstance(op, ast.Gt):
                specs.append({"lineno": lineno, "kind": "cmp_gt", "desc": f"Alter '>' to '<=' at line {lineno}"})
        elif isinstance(node, ast.Return) and isinstance(node.value, ast.Constant) and isinstance(node.value.value, bool):
            lineno = getattr(node, "lineno", 0)
            specs.append(
                {
                    "lineno": lineno,
                    "kind": "flip_bool_ret",
                    "desc": f"Invert boolean return {node.value.value} -> {not node.value.value} at line {lineno}",
                }
            )
        elif isinstance(node, ast.Raise) and node.exc is not None:
            lineno = getattr(node, "lineno", 0)
            specs.append({"lineno": lineno, "kind": "drop_raise", "desc": f"Disable raise statement at line {lineno}"})

    mutants: List[Dict[str, Any]] = []
    seen_code: set[str] = set()

    for idx, spec in enumerate(specs):
        if len(mutants) >= max_mutants:
            break
        mutated_tree = copy.deepcopy(tree)
        applied = _apply_single_mutation(mutated_tree, spec["lineno"], spec["kind"])
        if not applied:
            continue
        try:
            ast.fix_missing_locations(mutated_tree)
            mutated_code = ast.unparse(mutated_tree)
        except Exception:
            continue
        if mutated_code == source or mutated_code in seen_code:
            continue
        seen_code.add(mutated_code)
        mutants.append(
            {
                "mutant_id": f"mut-{len(mutants) + 1}",
                "line": spec["lineno"],
                "description": spec["desc"],
                "code": mutated_code,
            }
        )

    return mutants


def _apply_single_mutation(tree: ast.AST, target_line: int, kind: str) -> bool:
    for parent in ast.walk(tree):
        for field_name, child in ast.iter_fields(parent):
            if isinstance(child, list):
                for idx, item in enumerate(child):
                    if isinstance(item, ast.AST) and getattr(item, "lineno", 0) == target_line:
                        if kind == "drop_raise" and isinstance(item, ast.Raise):
                            child[idx] = ast.Pass()
                            return True
            if isinstance(child, ast.AST) and getattr(child, "lineno", 0) == target_line:
                if isinstance(child, ast.Compare) and len(child.ops) == 1:
                    if kind == "cmp_eq" and isinstance(child.ops[0], ast.Eq):
                        child.ops[0] = ast.NotEq()
                        return True
                    if kind == "cmp_lte" and isinstance(child.ops[0], ast.LtE):
                        child.ops[0] = ast.Gt()
                        return True
                    if kind == "cmp_gte" and isinstance(child.ops[0], ast.GtE):
                        child.ops[0] = ast.Lt()
                        return True
                    if kind == "cmp_lt" and isinstance(child.ops[0], ast.Lt):
                        child.ops[0] = ast.GtE()
                        return True
                    if kind == "cmp_gt" and isinstance(child.ops[0], ast.Gt):
                        child.ops[0] = ast.LtE()
                        return True
                if kind == "flip_bool_ret" and isinstance(child, ast.Return) and isinstance(child.value, ast.Constant) and isinstance(child.value.value, bool):
                    child.value = ast.Constant(value=not child.value.value)
                    return True
    return False


class MutationTester:
    """Executes AST mutants inside an isolated sandbox to measure test sensitivity."""

    def __init__(self, config: Optional[Config] = None) -> None:
        self.config = config or get_config()

    def run(
        self,
        analysis: RepositoryAnalysis,
        solution: ReferenceSolution,
        test_suite: GeneratedTestSuite,
        max_mutants: int = 5,
    ) -> MutationReport:
        use_docker = self.config.prefer_docker and is_docker_available()
        if not use_docker and not self.config.allow_unsafe_local_for_tests:
            return MutationReport(
                challenge_id=solution.challenge_id,
                status="sandbox_unavailable",
                execution_mode="sandbox_unavailable",
                message="MUTATION TESTING UNAVAILABLE — SANDBOX NOT AVAILABLE (Docker required).",
            )

        py_changes = [fc for fc in solution.file_changes if fc.path.endswith(".py") and not fc.path.endswith("__init__.py")]
        if not py_changes:
            return MutationReport(
                challenge_id=solution.challenge_id,
                status="skipped",
                execution_mode="docker_sandbox" if use_docker else "unsafe_local_test_only",
                message="No mutable non-init Python solution files found.",
            )

        target_fc = py_changes[0]
        mutants = generate_ast_mutants(target_fc.content, max_mutants=max_mutants)
        if not mutants:
            return MutationReport(
                challenge_id=solution.challenge_id,
                status="skipped",
                execution_mode="docker_sandbox" if use_docker else "unsafe_local_test_only",
                message="No AST mutants generated for target file.",
            )

        work_dir: Optional[Path] = None
        results: List[MutantResult] = []
        killed = 0
        survived = 0

        try:
            work_dir = RepositoryManager.create_isolated_copy(Path(analysis.root_path))
            root_resolved = work_dir.resolve()

            for fc in solution.file_changes:
                rel = validate_relative_path(fc.path)
                dest = (work_dir / rel).resolve()
                dest.relative_to(root_resolved)
                dest.parent.mkdir(parents=True, exist_ok=True)
                dest.write_text(fc.content, encoding="utf-8")

            test_rel = validate_relative_path(test_suite.test_file_path)
            test_dest = (work_dir / test_rel).resolve()
            test_dest.relative_to(root_resolved)
            test_dest.parent.mkdir(parents=True, exist_ok=True)
            test_dest.write_text(test_suite.test_code, encoding="utf-8")

            target_rel = validate_relative_path(target_fc.path)
            target_dest = (work_dir / target_rel).resolve()

            for mut in mutants:
                target_dest.write_text(mut["code"], encoding="utf-8")
                if use_docker:
                    cmd = build_docker_pytest_command(
                        work_dir=work_dir,
                        targets=[test_rel],
                        docker_image=self.config.docker_image,
                    )
                    env = None
                else:
                    cmd = [sys.executable, "-m", "pytest", "-q", "-x", test_rel]
                    env = {
                        "PATH": "/usr/bin:/bin:/usr/local/bin",
                        "PYTHONPATH": str(work_dir),
                        "PYTHONDONTWRITEBYTECODE": "1",
                    }
                try:
                    proc = subprocess.run(
                        cmd,
                        cwd=str(work_dir),
                        env=env,
                        capture_output=True,
                        text=True,
                        timeout=min(15, self.config.test_timeout_seconds),
                        shell=False,
                        check=False,
                    )
                    if proc.returncode != 0:
                        killed += 1
                        st = "killed"
                    else:
                        survived += 1
                        st = "survived"
                except subprocess.TimeoutExpired:
                    killed += 1
                    st = "timeout"

                results.append(
                    MutantResult(
                        mutant_id=mut["mutant_id"],
                        file_path=target_rel,
                        description=mut["description"],
                        line=mut["line"],
                        status=st,
                    )
                )
        finally:
            if work_dir and work_dir.exists():
                shutil.rmtree(work_dir, ignore_errors=True)

        total = len(results)
        score = (killed / total) * 100.0 if total else 0.0
        return MutationReport(
            challenge_id=solution.challenge_id,
            status="completed",
            mutants_total=total,
            mutants_killed=killed,
            mutants_survived=survived,
            mutation_score=score,
            execution_mode="docker_sandbox" if use_docker else "unsafe_local_test_only",
            message=f"Killed {killed}/{total} AST mutants ({score:.1f}% mutation score).",
            mutants=results,
        )
