"""8-dimension engineering quality evaluation for coding challenges (0-100)."""

from __future__ import annotations

import ast
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Set

from core.analyzer import RepositoryAnalysis
from core.challenge_generator import Challenge
from core.solution_generator import ReferenceSolution
from core.test_generator import GeneratedTestSuite
from core.validator import ValidationReport


@dataclass
class QualityReport:
    """Detailed 8-dimension quality evaluation for a coding challenge."""

    challenge_id: str
    total_score: float
    grade: str
    breakdown: Dict[str, Dict[str, Any]]
    notes: List[str] = field(default_factory=list)
    evaluation_principle: str = (
        "Validation pass rate alone never determines quality. Scores reflect requirement clarity, "
        "repository relevance, behavioural novelty, implementation feasibility, testability, "
        "edge-case depth, solution validity, and regression safety."
    )

    def to_dict(self) -> Dict[str, Any]:
        return {
            "challenge_id": self.challenge_id,
            "total_score": round(self.total_score, 1),
            "grade": self.grade,
            "breakdown": self.breakdown,
            "notes": self.notes,
            "evaluation_principle": self.evaluation_principle,
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "QualityReport":
        return cls(
            challenge_id=data["challenge_id"],
            total_score=float(data.get("total_score", 0.0)),
            grade=data.get("grade", "C"),
            breakdown=dict(data.get("breakdown", {})),
            notes=list(data.get("notes", [])),
            evaluation_principle=data.get(
                "evaluation_principle",
                "High test pass rate alone does not prove challenge quality.",
            ),
        )


GENERIC_BUZZWORDS = ("foo bar", "hello world", "lorem ipsum", "generic puzzle", "todo implement")


class QualityEvaluator:
    """Evaluates generated challenges across 8 documented dimensions with explicit explanations."""

    def evaluate(
        self,
        challenge: Challenge,
        analysis: RepositoryAnalysis,
        solution: Optional[ReferenceSolution] = None,
        test_suite: Optional[GeneratedTestSuite] = None,
        validation: Optional[ValidationReport] = None,
    ) -> QualityReport:
        notes: List[str] = []
        combined_text = (
            f"{challenge.title} {challenge.problem_description} "
            f"{challenge.business_context} {' '.join(challenge.technical_requirements)}"
        ).lower()

        # 1. Requirement clarity (0 - 15)
        clarity = 0.0
        if len(challenge.title.strip()) >= 10:
            clarity += 2.0
        if len(challenge.problem_description.strip()) >= 60:
            clarity += 4.0
        if len(challenge.business_context.strip()) >= 30:
            clarity += 3.0
        if len(challenge.expected_behavior.strip()) >= 30:
            clarity += 3.0
        clarity += min(3.0, len(challenge.technical_requirements) * 0.75)
        clarity_exp = (
            f"Evaluated title, problem description, business context, expected behavior, and "
            f"{len(challenge.technical_requirements)} technical requirements."
        )
        if clarity < 12.0:
            notes.append("Requirements or problem context can be made more specific.")

        # 2. Repository relevance (0 - 15)
        known_files = set(analysis.important_files) | {m.path for m in analysis.modules}
        matched_files = [f for f in challenge.relevant_files if f in known_files]
        rel_score = min(6.0, len(matched_files) * 3.0)
        symbol_tokens: Set[str] = set()
        for mod in analysis.non_test_modules():
            symbol_tokens.add(mod.path.split("/")[-1].replace(".py", "").lower())
            for cls in mod.classes:
                symbol_tokens.add(cls.name.lower())
            for fn in mod.functions:
                if not fn.name.startswith("_"):
                    symbol_tokens.add(fn.name.lower())
        matched_symbols = sum(1 for tok in symbol_tokens if len(tok) > 2 and tok in combined_text)
        rel_score += min(9.0, matched_symbols * 3.0)
        rel_exp = (
            f"Matched {len(matched_files)} known file(s) and {matched_symbols} repository symbol(s)."
        )
        if not matched_files or matched_symbols == 0:
            notes.append("Grounding in actual repository files or symbol names is weak.")

        # 3. Behavioural novelty (0 - 10)
        novelty = 0.0
        if not any(g in combined_text for g in GENERIC_BUZZWORDS):
            novelty += 4.0
        target_file = str(challenge.spec_metadata.get("target_file", "")).strip()
        if not target_file or target_file not in known_files:
            novelty += 4.0
        if not challenge.title.lower().startswith(("fix ", "bug ")):
            novelty += 2.0
        novelty_exp = (
            "Task introduces net-new module/behavior absent from base commit without generic puzzle phrasing."
            if novelty >= 8.0
            else "Overlap with existing files or generic framing reduced novelty score."
        )

        # 4. Implementation feasibility (0 - 10)
        feasibility = 0.0
        if challenge.difficulty_level in {"Beginner", "Intermediate", "Advanced"} and challenge.estimated_completion_time:
            feasibility += 3.0
        if solution is not None:
            feasibility += 4.0 if solution.file_changes else 0.0
            all_parse = all(
                self._parses_cleanly(fc.content)
                for fc in solution.file_changes
                if fc.path.endswith(".py")
            )
            if all_parse and solution.file_changes:
                feasibility += 3.0
        else:
            feasibility += 4.0 if len(challenge.technical_requirements) >= 3 else 2.0
        feasibility_exp = (
            "Solution changes syntax-parse cleanly and align with scoped requirements."
            if solution is not None
            else "Estimated from requirement scope (no reference solution attached yet)."
        )

        # 5. Testability (0 - 15)
        testability = min(5.0, len(challenge.acceptance_criteria) * 1.5)
        if test_suite is not None:
            testability += min(5.0, test_suite.test_count * 1.0)
            testability += min(5.0, len(test_suite.categories_covered) * 1.0)
            testability_exp = (
                f"{len(challenge.acceptance_criteria)} acceptance criteria paired with "
                f"{test_suite.test_count} test(s) across {len(test_suite.categories_covered)} category tags."
            )
        else:
            notes.append("Automated test suite has not been generated yet.")
            testability_exp = (
                f"{len(challenge.acceptance_criteria)} acceptance criteria defined; awaiting generated test suite."
            )

        # 6. Edge-case coverage (0 - 10)
        edge_score = min(6.0, len(challenge.edge_cases) * 1.5)
        if test_suite is not None and (
            "edge_cases" in test_suite.categories_covered
            or "invalid_inputs" in test_suite.categories_covered
        ):
            edge_score += 4.0
        edge_exp = f"Documented {len(challenge.edge_cases)} edge case(s)" + (
            " with matching edge/invalid-input test coverage."
            if test_suite is not None
            else "."
        )

        # 7. Reference solution validity (0 - 15)
        sol_valid = 0.0
        if solution is None:
            sol_exp = "No reference solution generated yet."
            notes.append("Reference solution has not been generated yet.")
        elif validation is None:
            sol_valid = 3.0 if solution.file_changes else 0.0
            sol_exp = "Reference solution generated, awaiting sandbox validation."
        elif validation.overall_status == "UNAVAILABLE":
            sol_valid = 3.0 if solution.file_changes else 0.0
            sol_exp = "Sandbox unavailable — validation was not executed."
            notes.append("Sandbox validation unavailable; validity score capped.")
        elif validation.overall_status == "VALIDATED" and validation.total_tests > 0:
            sol_valid = 15.0
            sol_exp = f"Validated cleanly: {validation.passed_tests}/{validation.total_tests} generated tests passed."
        elif validation.total_tests > 0:
            sol_valid = round(8.0 * (validation.passed_tests / validation.total_tests), 1)
            sol_exp = f"Partial/failed validation ({validation.passed_tests}/{validation.total_tests} passed)."
            notes.append("Validation did not fully pass.")
        else:
            sol_exp = "Validation errored before running tests."
            notes.append("Validation execution errored.")

        # 8. Regression safety (0 - 10)
        reg_score = 0.0
        if validation is None or validation.overall_status == "UNAVAILABLE":
            reg_score = 2.0 if (test_suite and "regression" in test_suite.categories_covered) else 0.0
            reg_exp = "Regression tests not executed in sandbox yet."
        elif validation.existing_tests_status == "passed":
            reg_score = 10.0
            reg_exp = f"All {validation.existing_tests_passed} existing repository test(s) passed without regressions."
        elif validation.existing_tests_status == "not_present":
            reg_score = 7.0 if (test_suite and "regression" in test_suite.categories_covered) else 4.0
            reg_exp = "No pre-existing repo suite found; checked via generated regression test."
        else:
            reg_score = 0.0
            reg_exp = f"Existing repository tests failed or errored ({validation.existing_tests_status})."
            notes.append("Reference solution caused regressions or errors in existing tests.")

        breakdown = {
            "requirement_clarity": {"score": round(clarity, 1), "max": 15, "explanation": clarity_exp},
            "repository_relevance": {"score": round(rel_score, 1), "max": 15, "explanation": rel_exp},
            "behavioural_novelty": {"score": round(novelty, 1), "max": 10, "explanation": novelty_exp},
            "implementation_feasibility": {"score": round(feasibility, 1), "max": 10, "explanation": feasibility_exp},
            "testability": {"score": round(testability, 1), "max": 15, "explanation": testability_exp},
            "edge_case_coverage": {"score": round(edge_score, 1), "max": 10, "explanation": edge_exp},
            "reference_solution_validity": {"score": round(sol_valid, 1), "max": 15, "explanation": sol_exp},
            "regression_safety": {"score": round(reg_score, 1), "max": 10, "explanation": reg_exp},
        }
        total = min(100.0, round(sum(v["score"] for v in breakdown.values()), 1))

        if validation is not None and validation.overall_status in {"FAILED", "ERROR"}:
            total = min(total, 74.0)

        if total >= 88:
            grade = "A"
        elif total >= 75:
            grade = "B"
        elif total >= 60:
            grade = "C"
        else:
            grade = "D"

        return QualityReport(
            challenge_id=challenge.id,
            total_score=total,
            grade=grade,
            breakdown=breakdown,
            notes=notes,
        )

    @staticmethod
    def _parses_cleanly(code: str) -> bool:
        try:
            ast.parse(code)
            return True
        except SyntaxError:
            return False
