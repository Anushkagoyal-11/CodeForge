"""Challenge quality scoring across 6 engineering dimensions (0-100)."""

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
    """Detailed quality evaluation for a coding challenge."""

    challenge_id: str
    total_score: float
    grade: str
    breakdown: Dict[str, Dict[str, Any]]
    notes: List[str] = field(default_factory=list)
    evaluation_principle: str = (
        "High test pass rate only validates functional consistency (up to 15/100 points); "
        "overall quality depends equally on requirement completeness, realism, repository "
        "relevance, test diversity, and edge-case depth."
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
    """Evaluates generated challenges across 6 orthogonal quality dimensions."""

    def evaluate(
        self,
        challenge: Challenge,
        analysis: RepositoryAnalysis,
        solution: Optional[ReferenceSolution] = None,
        test_suite: Optional[GeneratedTestSuite] = None,
        validation: Optional[ValidationReport] = None,
    ) -> QualityReport:
        notes: List[str] = []

        # 1. Requirement completeness (0 - 20)
        req_score = 0.0
        if len(challenge.title.strip()) >= 10:
            req_score += 2.0
        if len(challenge.problem_description.strip()) >= 60:
            req_score += 4.0
        if len(challenge.business_context.strip()) >= 30:
            req_score += 3.0
        if len(challenge.expected_behavior.strip()) >= 30:
            req_score += 3.0
        req_score += min(4.0, len(challenge.technical_requirements) * 1.0)
        req_score += min(3.0, len(challenge.acceptance_criteria) * 1.0)
        if challenge.difficulty_level in {"Beginner", "Intermediate", "Advanced"} and challenge.estimated_completion_time:
            req_score += 1.0
        if req_score < 16.0:
            notes.append("Requirements or acceptance criteria could be more detailed.")

        # 2. Realism (0 - 15)
        realism_score = 0.0
        combined_text = (
            f"{challenge.title} {challenge.problem_description} "
            f"{challenge.business_context} {' '.join(challenge.technical_requirements)}"
        ).lower()
        if not any(g in combined_text for g in GENERIC_BUZZWORDS):
            realism_score += 4.0
        else:
            notes.append("Challenge text contains generic placeholder phrasing.")

        actionable_markers = (
            "raise",
            "validate",
            "return",
            "preserve",
            "limit",
            "error",
            "timeout",
            "retry",
            "cache",
            "filter",
            "audit",
            "paginate",
            "thread",
            "boundary",
            "api",
        )
        hits = sum(1 for marker in actionable_markers if marker in combined_text)
        realism_score += min(7.0, hits * 1.2)
        if len(challenge.business_context.strip()) >= 50:
            realism_score += 4.0
        elif len(challenge.business_context.strip()) >= 20:
            realism_score += 2.0

        # 3. Repository relevance (0 - 15)
        rel_score = 0.0
        known_files = set(analysis.important_files) | {m.path for m in analysis.modules}
        matched_files = [f for f in challenge.relevant_files if f in known_files]
        if matched_files:
            rel_score += min(6.0, len(matched_files) * 3.0)
        else:
            notes.append("Relevant files do not directly match analyzed repository paths.")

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
        if matched_symbols == 0:
            notes.append("Challenge text rarely references actual symbol names from the codebase.")

        # 4. Edge-case coverage (0 - 15)
        edge_score = 0.0
        edge_count = len(challenge.edge_cases)
        edge_score += min(9.0, edge_count * 2.25)
        if test_suite is not None:
            test_lower = test_suite.test_code.lower()
            if "edge_cases" in test_suite.categories_covered:
                edge_score += 3.0
            if any(k in test_lower for k in ("pytest.raises", "empty", "zero", "boundary", "none")):
                edge_score += 3.0
        else:
            notes.append("Edge-case test alignment not yet evaluated (no test suite attached).")

        # 5. Test coverage (0 - 20)
        test_score = 0.0
        if test_suite is not None:
            test_score += min(8.0, test_suite.test_count * 1.6)
            cat_count = len(test_suite.categories_covered)
            test_score += min(12.0, cat_count * 2.4)
            missing_cats = sorted(
                {"normal", "edge_cases", "invalid_inputs", "error_handling", "regression"}
                - set(test_suite.categories_covered)
            )
            if missing_cats:
                notes.append(f"Test suite missing explicit coverage for: {', '.join(missing_cats)}.")
        else:
            notes.append("Automated test suite has not been generated yet.")

        # 6. Reference solution validity (0 - 15) -- intentionally capped so pass rate alone cannot dominate
        sol_score = 0.0
        if solution is not None:
            if solution.file_changes:
                sol_score += 3.0
            if len(solution.explanation.strip()) >= 30:
                sol_score += 2.0
            all_parse = True
            for fc in solution.file_changes:
                if fc.path.endswith(".py"):
                    try:
                        ast.parse(fc.content)
                    except SyntaxError:
                        all_parse = False
                        break
            if all_parse and solution.file_changes:
                sol_score += 3.0
            if validation is not None:
                if validation.overall_status == "VALIDATED" and validation.total_tests > 0:
                    sol_score += 7.0
                elif validation.total_tests > 0:
                    sol_score += round(4.0 * (validation.passed_tests / validation.total_tests), 2)
                if validation.existing_tests_status == "failed":
                    sol_score = max(0.0, sol_score - 3.0)
                    notes.append("Reference solution caused regressions in existing repository tests.")
        else:
            notes.append("Reference solution has not been generated or validated yet.")

        breakdown = {
            "requirement_completeness": {"score": round(req_score, 1), "max": 20},
            "realism": {"score": round(realism_score, 1), "max": 15},
            "repository_relevance": {"score": round(rel_score, 1), "max": 15},
            "edge_case_coverage": {"score": round(edge_score, 1), "max": 15},
            "test_coverage": {"score": round(test_score, 1), "max": 20},
            "reference_solution_validity": {"score": round(sol_score, 1), "max": 15},
        }
        total = sum(v["score"] for v in breakdown.values())
        total = min(100.0, round(total, 1))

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
