"""Pre-acceptance challenge verification gates and requirement-to-test traceability."""

from __future__ import annotations

import ast
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Set

from core.analyzer import RepositoryAnalysis
from core.challenge_generator import Challenge

BUG_FIX_PREFIXES = ("fix ", "patch ", "repair ", "resolve bug", "debug ", "hotfix ")
AMBIGUOUS_PHRASES = ("etc.", "and so on", "something like", "maybe ", "tbd", "todo")


@dataclass
class GateCheckResult:
    gate: str
    passed: bool
    detail: str

    def to_dict(self) -> Dict[str, Any]:
        return {"gate": self.gate, "passed": self.passed, "detail": self.detail}


@dataclass
class VerificationSummary:
    challenge_id: str
    accepted: bool
    checks: List[GateCheckResult] = field(default_factory=list)
    rejection_reasons: List[str] = field(default_factory=list)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "challenge_id": self.challenge_id,
            "accepted": self.accepted,
            "checks": [c.to_dict() for c in self.checks],
            "rejection_reasons": self.rejection_reasons,
        }


class ChallengeVerificationGate:
    """Validates generated challenges before acceptance against repository facts and quality rules."""

    def verify(
        self,
        challenge: Challenge,
        analysis: RepositoryAnalysis,
        existing_challenges: List[Challenge] | None = None,
    ) -> VerificationSummary:
        checks: List[GateCheckResult] = []
        known_files: Set[str] = (
            set(analysis.important_files)
            | {m.path for m in analysis.modules}
            | set(analysis.test_files)
        )
        known_symbols: Set[str] = set()
        for mod in analysis.modules:
            known_symbols.add(Path(mod.path).stem)
            for cls in mod.classes:
                known_symbols.add(cls.name)
                for m in cls.methods:
                    known_symbols.add(m.name)
            for fn in mod.functions:
                known_symbols.add(fn.name)
        for lres in analysis.language_results:
            for sym in lres.get("classes", []) + lres.get("functions", []):
                if sym.get("name"):
                    known_symbols.add(sym["name"])

        # 1. Schema completeness
        schema_ok = all(
            [
                bool(challenge.id.strip()),
                len(challenge.title.strip()) >= 8,
                len(challenge.problem_description.strip()) >= 40,
                len(challenge.business_context.strip()) >= 20,
                len(challenge.expected_behavior.strip()) >= 20,
                len(challenge.technical_requirements) >= 2,
                len(challenge.acceptance_criteria) >= 2,
                len(challenge.edge_cases) >= 2,
            ]
        )
        checks.append(
            GateCheckResult(
                "schema_validity",
                schema_ok,
                "All required specification sections populated." if schema_ok else "Missing or undersized specification fields.",
            )
        )

        # 2. Referenced files exist
        files_exist = bool(challenge.relevant_files) and all(
            rf in known_files for rf in challenge.relevant_files
        )
        checks.append(
            GateCheckResult(
                "referenced_files_exist",
                files_exist,
                "All relevant_files exist in repository snapshot."
                if files_exist
                else f"Unknown file reference in {challenge.relevant_files}.",
            )
        )

        # 3. Referenced symbol exists (when specified)
        sym = (challenge.target_symbol or "").strip()
        symbol_exists = (not sym) or (sym in known_symbols)
        checks.append(
            GateCheckResult(
                "referenced_symbols_exist",
                symbol_exists,
                f"Target symbol '{sym}' verified in AST."
                if symbol_exists
                else f"Target symbol '{sym}' not found in repository AST.",
            )
        )

        # 4. Feature-development check (not pure bug fix)
        title_low = challenge.title.strip().lower()
        is_feature = not any(title_low.startswith(pref) for pref in BUG_FIX_PREFIXES)
        checks.append(
            GateCheckResult(
                "feature_development_task",
                is_feature,
                "Task introduces new capability or behavior extension."
                if is_feature
                else "Task appears framed as a bug fix rather than feature development.",
            )
        )

        # 5. Novelty: proposed new target_file shouldn't already exist verbatim
        target_file = str(challenge.spec_metadata.get("target_file", "")).strip()
        novel = (not target_file) or (target_file not in known_files)
        checks.append(
            GateCheckResult(
                "behavioural_novelty",
                novel,
                "Proposed feature module/extension is absent from base commit."
                if novel
                else f"Target module '{target_file}' already exists in repository.",
            )
        )

        # 6. Ambiguity check
        blob = f"{challenge.problem_description} {' '.join(challenge.technical_requirements)}".lower()
        unambiguous = not any(p in blob for p in AMBIGUOUS_PHRASES)
        checks.append(
            GateCheckResult(
                "unambiguous_requirements",
                unambiguous,
                "Requirements are concrete and unambiguous."
                if unambiguous
                else "Requirements contain vague phrasing (etc./TBD/TODO).",
            )
        )

        # 7. Testability check
        testable = len(challenge.acceptance_criteria) >= 2 and any(
            k in challenge.expected_behavior.lower()
            for k in ("return", "raise", "pass", "fail", "record", "true", "false", "valueerror", "typeerror", "error")
        )
        checks.append(
            GateCheckResult(
                "testable_outcomes",
                testable,
                "Expected behavior defines verifiable inputs, outputs, or exceptions."
                if testable
                else "Expected behavior lacks verifiable assertion criteria.",
            )
        )

        # 8. Duplicate check against sibling tasks
        is_unique = True
        if existing_challenges:
            curr_tokens = set(re.findall(r"[a-z0-9_]+", f"{challenge.title} {challenge.target_module} {challenge.archetype}".lower()))
            for sib in existing_challenges:
                if sib.id == challenge.id:
                    continue
                sib_tokens = set(re.findall(r"[a-z0-9_]+", f"{sib.title} {sib.target_module} {sib.archetype}".lower()))
                if curr_tokens and sib_tokens:
                    jaccard = len(curr_tokens & sib_tokens) / len(curr_tokens | sib_tokens)
                    if jaccard >= 0.72:
                        is_unique = False
                        break
        checks.append(
            GateCheckResult(
                "non_duplicate",
                is_unique,
                "Distinct from sibling tasks in batch." if is_unique else "Too similar to another generated task.",
            )
        )

        rejections = [c.detail for c in checks if not c.passed]
        return VerificationSummary(
            challenge_id=challenge.id,
            accepted=len(rejections) == 0,
            checks=checks,
            rejection_reasons=rejections,
        )


def build_requirement_traceability(
    challenge: Challenge, test_code: str
) -> List[Dict[str, Any]]:
    """Map each acceptance criterion & edge case to matching pytest test functions."""
    test_funcs: List[Dict[str, str]] = []
    try:
        tree = ast.parse(test_code)
        lines = test_code.splitlines()
        for node in ast.walk(tree):
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name.startswith("test_"):
                ls = getattr(node, "lineno", 1)
                le = getattr(node, "end_lineno", ls) or ls
                body_text = "\n".join(lines[ls - 1 : le]).lower()
                test_funcs.append({"name": node.name, "body": body_text})
    except SyntaxError:
        return []

    traceability: List[Dict[str, Any]] = []
    criteria = list(challenge.acceptance_criteria) + [f"Edge case: {e}" for e in challenge.edge_cases]
    for crit in criteria:
        tokens = [
            t
            for t in re.findall(r"[a-z0-9_]+", crit.lower())
            if len(t) >= 4 and t not in {"with", "that", "from", "when", "this", "remains", "edge", "case"}
        ]
        matched: List[str] = []
        for tf in test_funcs:
            if any(tok in tf["name"].lower() or tok in tf["body"] for tok in tokens):
                matched.append(tf["name"])
        if not matched and test_funcs:
            if "edge" in crit.lower() or "raise" in crit.lower() or "invalid" in crit.lower():
                matched = [tf["name"] for tf in test_funcs if "edge" in tf["name"] or "invalid" in tf["name"] or "error" in tf["name"]][:2]
            elif "regression" in crit.lower() or "existing" in crit.lower() or "intact" in crit.lower():
                matched = [tf["name"] for tf in test_funcs if "regression" in tf["name"]][:2]
        traceability.append(
            {
                "requirement": crit,
                "covered": len(matched) > 0,
                "tests": matched,
            }
        )
    return traceability
