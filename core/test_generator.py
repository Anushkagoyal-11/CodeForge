"""Independent Pytest test suite generator for coding challenges."""

from __future__ import annotations

import ast
import json
import re
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

from core.analyzer import RepositoryAnalysis
from core.challenge_generator import Challenge, GenerationError, call_openai_json
from core.config import Config, get_config, get_logger
from services.challenge_generation.verifier import build_requirement_traceability

logger = get_logger(__name__)


@dataclass
class GeneratedTestSuite:
    """Represents a generated Pytest suite for a coding challenge."""

    challenge_id: str
    test_file_path: str
    test_code: str
    categories_covered: List[str] = field(default_factory=list)
    test_count: int = 0
    generation_mode: str = "fallback"
    requirement_traceability: List[Dict[str, Any]] = field(default_factory=list)
    created_at: str = field(default_factory=lambda: datetime.now(timezone.utc).isoformat())

    def to_dict(self) -> Dict[str, Any]:
        return {
            "challenge_id": self.challenge_id,
            "test_file_path": self.test_file_path,
            "test_code": self.test_code,
            "categories_covered": self.categories_covered,
            "test_count": self.test_count,
            "generation_mode": self.generation_mode,
            "requirement_traceability": self.requirement_traceability,
            "created_at": self.created_at,
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "GeneratedTestSuite":
        return cls(
            challenge_id=data["challenge_id"],
            test_file_path=data["test_file_path"],
            test_code=data["test_code"],
            categories_covered=list(data.get("categories_covered", [])),
            test_count=int(data.get("test_count", 0)),
            generation_mode=data.get("generation_mode", "fallback"),
            requirement_traceability=list(data.get("requirement_traceability", [])),
            created_at=data.get("created_at", datetime.now(timezone.utc).isoformat()),
        )


def count_pytest_functions(test_code: str) -> int:
    """Count top-level and class-level `test_*` functions via Python AST."""
    try:
        tree = ast.parse(test_code)
    except SyntaxError:
        return 0
    count = 0
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name.startswith("test_"):
            count += 1
    return count


def detect_test_categories(test_code: str) -> List[str]:
    """Detect which of the 5 test categories are represented in a test suite."""
    lower = test_code.lower()
    checks = {
        "normal": ("normal", "basic", "happy", "valid", "succeed"),
        "edge_cases": ("edge", "boundary", "empty", "zero", "capacity", "exact"),
        "invalid_inputs": ("invalid", "typeerror", "valueerror", "reject", "malformed", "non_dict"),
        "error_handling": ("error", "exception", "raises", "fail", "retry", "exceeded"),
        "regression": ("regression", "existing", "preserve", "unaffected", "unchanged"),
    }
    covered: List[str] = []
    for cat, tokens in checks.items():
        if any(tok in lower for tok in tokens):
            covered.append(cat)
    return covered


def _module_import_path(rel_path: str) -> str:
    clean = rel_path.replace("\\", "/")
    if clean.endswith(".py"):
        clean = clean[:-3]
    if clean.endswith("/__init__"):
        clean = clean[: -len("/__init__")]
    return clean.replace("/", ".")


class TestGenerator:
    """Generates independent Pytest test suites from challenge specifications."""

    __test__ = False

    def __init__(self, config: Optional[Config] = None) -> None:
        self.config = config or get_config()

    def generate(
        self,
        challenge: Challenge,
        analysis: RepositoryAnalysis,
        target_files: Optional[List[str]] = None,
        mode: str = "auto",
    ) -> GeneratedTestSuite:
        use_llm = (
            challenge.generation_mode == "llm" and self.config.has_openai_key and mode != "fallback"
        )
        if mode == "llm":
            if not self.config.has_openai_key:
                raise GenerationError("LLM mode requested, but OPENAI_API_KEY is not configured.")
            use_llm = True

        if use_llm:
            return self._generate_with_llm(challenge, analysis, target_files=target_files)
        return self._generate_deterministic_fallback(challenge, analysis)

    def _generate_with_llm(
        self,
        challenge: Challenge,
        analysis: RepositoryAnalysis,
        target_files: Optional[List[str]] = None,
    ) -> GeneratedTestSuite:
        """Generate tests from the challenge spec & original repo ONLY (never solution code)."""
        safe_id = re.sub(r"[^a-zA-Z0-9_]", "_", challenge.id)
        test_rel_path = f"tests/test_codeforge_{safe_id}.py"

        system_prompt = (
            "You are a senior QA & software engineer writing an independent Pytest suite. "
            "Write tests strictly from the challenge requirements, expected behavior, and edge cases "
            "plus the original repository API. Cover all 5 categories: normal use cases, edge cases, "
            "invalid inputs, error handling, and regression scenarios. Return strict JSON."
        )
        user_prompt = f"""Write an independent Pytest file (`{test_rel_path}`) to verify the following challenge.

Challenge Specification:
{json.dumps(challenge.to_dict(), indent=2)}

Expected Files Involved: {target_files or challenge.relevant_files}

Repository Summary:
{analysis.build_prompt_context(max_source_chars=6000)}

Requirements for the test suite:
1. Must be valid Python 3.9+ Pytest code with explicit `pytest.raises` checks where errors are expected.
2. Include clearly labeled test functions covering:
   - Normal use cases
   - Edge cases
   - Invalid inputs
   - Error handling
   - Regression scenarios (existing repository functionality still works)
3. Ensure `sys.path` includes the repository root cleanly if needed.

Return JSON with:
- "test_code": complete pytest Python source code
"""
        last_error: Optional[Exception] = None
        for attempt in range(2):
            try:
                payload = call_openai_json(
                    self.config,
                    system_prompt=system_prompt,
                    user_prompt=user_prompt,
                    seed=challenge.seed,
                    temperature=0.2,
                )
                code = str(payload.get("test_code", "")).strip()
                if not code:
                    raise GenerationError("AI returned empty 'test_code'.")
                try:
                    ast.parse(code, filename=test_rel_path)
                except SyntaxError as exc:
                    raise GenerationError(
                        f"Syntax error in generated test suite line {exc.lineno}: {exc.msg}"
                    ) from exc

                test_count = count_pytest_functions(code)
                if test_count == 0:
                    raise GenerationError("Generated test code contains no `test_*` functions.")

                return GeneratedTestSuite(
                    challenge_id=challenge.id,
                    test_file_path=test_rel_path,
                    test_code=code + "\n",
                    categories_covered=detect_test_categories(code),
                    test_count=test_count,
                    generation_mode="llm",
                    requirement_traceability=build_requirement_traceability(challenge, code),
                )
            except GenerationError as exc:
                last_error = exc
                logger.warning("LLM test generation attempt %d failed: %s", attempt + 1, exc)

        raise GenerationError(f"Failed to generate test suite via OpenAI: {last_error}")

    def _generate_deterministic_fallback(
        self, challenge: Challenge, analysis: RepositoryAnalysis
    ) -> GeneratedTestSuite:
        safe_id = re.sub(r"[^a-zA-Z0-9_]", "_", challenge.id)
        test_rel_path = f"tests/test_codeforge_{safe_id}.py"
        pkg_prefix = challenge.spec_metadata.get("pkg_prefix", "")
        target_file = challenge.spec_metadata.get(
            "target_file", f"{pkg_prefix}codeforge_feature.py"
        )
        import_mod = _module_import_path(target_file)
        existing_mod_path = challenge.target_module or (
            analysis.important_files[0] if analysis.important_files else ""
        )

        test_code = self._build_archetype_tests(
            archetype=challenge.archetype,
            import_mod=import_mod,
            existing_mod_path=existing_mod_path,
        )

        ast.parse(test_code, filename=test_rel_path)
        test_count = count_pytest_functions(test_code)
        categories = detect_test_categories(test_code)

        return GeneratedTestSuite(
            challenge_id=challenge.id,
            test_file_path=test_rel_path,
            test_code=test_code,
            categories_covered=categories,
            test_count=test_count,
            generation_mode="fallback",
            requirement_traceability=build_requirement_traceability(challenge, test_code),
        )

    @staticmethod
    def _build_archetype_tests(
        archetype: str,
        import_mod: str,
        existing_mod_path: str,
    ) -> str:
        header = f'''"""Independent Pytest suite validating challenge requirements."""

import ast
import json
from pathlib import Path
import sys
import pytest

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))
'''
        regression_block = f'''

# --- Regression scenarios ---
def test_regression_existing_module_intact():
    """Verify the original target repository file was not corrupted or broken."""
    target_path = REPO_ROOT / "{existing_mod_path}"
    if target_path.exists() and target_path.suffix == ".py":
        source = target_path.read_text(encoding="utf-8")
        tree = ast.parse(source, filename=str(target_path))
        assert len(tree.body) > 0
'''

        if archetype == "ttl_cache":
            body = f'''
from {import_mod} import TTLCache, cached_execution


class FakeClock:
    def __init__(self, start: float = 100.0) -> None:
        self.now = start

    def __call__(self) -> float:
        return self.now

    def advance(self, seconds: float) -> None:
        self.now += seconds


# --- Normal use cases ---
def test_normal_cache_hit_and_decorator():
    clock = FakeClock()
    cache = TTLCache(max_size=4, ttl_seconds=10.0, clock=clock)
    calls = {{"count": 0}}

    @cached_execution(cache)
    def compute(x: int) -> int:
        calls["count"] += 1
        return x * 2

    assert compute(5) == 10
    assert compute(5) == 10
    assert calls["count"] == 1
    assert cache.stats()["hits"] == 1
    assert cache.stats()["misses"] == 1


# --- Edge cases ---
def test_edge_falsy_values_lru_eviction_and_exact_ttl_boundary():
    clock = FakeClock()
    cache = TTLCache(max_size=2, ttl_seconds=5.0, clock=clock)

    cache.set("zero", 0)
    cache.set("none_val", None)
    assert cache.get("zero", default="MISS") == 0
    assert cache.get("none_val", default="MISS") is None

    # Touch "zero" so "none_val" becomes least-recently-used
    assert cache.get("zero") == 0
    cache.set("third", 3)
    assert cache.contains("zero") is True
    assert cache.contains("none_val") is False
    assert cache.stats()["evictions"] == 1

    # Exact TTL boundary expires entry
    clock.advance(5.0)
    assert cache.get("zero", default="EXPIRED") == "EXPIRED"


# --- Invalid inputs ---
def test_invalid_inputs_rejected():
    with pytest.raises(ValueError):
        TTLCache(max_size=0, ttl_seconds=5.0)
    with pytest.raises(ValueError):
        TTLCache(max_size=4, ttl_seconds=-1.0)
    with pytest.raises(ValueError):
        TTLCache(max_size=True, ttl_seconds=5.0)  # bool rejected as int
    cache = TTLCache(max_size=2, ttl_seconds=5.0)
    with pytest.raises(TypeError):
        cache.set(["unhashable"], 123)


# --- Error handling ---
def test_error_handling_does_not_cache_exceptions_and_invalidate():
    cache = TTLCache(max_size=4, ttl_seconds=10.0)
    attempts = {{"n": 0}}

    @cached_execution(cache)
    def flaky(val: int) -> int:
        attempts["n"] += 1
        if attempts["n"] == 1:
            raise RuntimeError("transient error")
        return val + 1

    with pytest.raises(RuntimeError, match="transient error"):
        flaky(10)
    assert flaky(10) == 11
    assert attempts["n"] == 2
    assert cache.invalidate("missing") is False
    cache.clear()
    assert cache.stats()["size"] == 0
'''
            return header + body + regression_block

        if archetype == "batch_runner":
            body = f'''
from {import_mod} import BatchRunner, build_batch_runner


# --- Normal use cases ---
def test_normal_batch_execution_preserves_order():
    runner = build_batch_runner(lambda x: x * 10, max_retries=0)
    summary = runner.run([1, 2, 3])
    assert summary.total == 3
    assert summary.succeeded == 3
    assert summary.failed == 0
    assert summary.skipped == 0
    assert summary.success_rate == 1.0
    assert [r.result for r in summary.results] == [10, 20, 30]


# --- Edge cases ---
def test_edge_empty_batch_and_transient_retry_recovery():
    runner = BatchRunner(lambda x: x, max_retries=1)
    empty = runner.run([])
    assert empty.total == 0
    assert empty.success_rate == 1.0

    attempts = {{"b": 0}}

    def flaky(item: str) -> str:
        if item == "b" and attempts["b"] == 0:
            attempts["b"] += 1
            raise ConnectionError("temporary glitch")
        return item.upper()

    retry_runner = BatchRunner(flaky, max_retries=1)
    res = retry_runner.run(["a", "b"])
    assert res.succeeded == 2
    assert res.results[1].attempts == 2
    assert res.results[1].result == "B"


# --- Invalid inputs ---
def test_invalid_inputs_rejected():
    with pytest.raises(TypeError):
        BatchRunner("not_callable")  # type: ignore[arg-type]
    with pytest.raises(ValueError):
        BatchRunner(lambda x: x, max_retries=-1)
    runner = BatchRunner(lambda x: x)
    with pytest.raises(TypeError):
        runner.run("abc")  # string should not be iterated as batch items
    with pytest.raises(TypeError):
        runner.run(None)  # type: ignore[arg-type]


# --- Error handling ---
def test_error_handling_partial_failure_and_stop_on_error():
    def strict_parse(val: str) -> int:
        return int(val)

    cont_runner = BatchRunner(strict_parse, max_retries=1, stop_on_error=False)
    cont_summary = cont_runner.run(["1", "bad", "3"])
    assert cont_summary.succeeded == 2
    assert cont_summary.failed == 1
    assert cont_summary.results[1].status == "failed"
    assert "ValueError" in (cont_summary.results[1].error or "")

    halt_runner = BatchRunner(strict_parse, max_retries=0, stop_on_error=True)
    halt_summary = halt_runner.run(["1", "bad", "3", "4"])
    assert halt_summary.succeeded == 1
    assert halt_summary.failed == 1
    assert halt_summary.skipped == 2
    assert halt_summary.results[2].status == "skipped"
'''
            return header + body + regression_block

        if archetype == "audit_trail":
            body = f'''
from {import_mod} import AuditTrail


# --- Normal use cases ---
def test_normal_record_track_query_and_export():
    trail = AuditTrail(max_events=50)
    trail.record("create_item", status="success", actor="alice", metadata={{"id": 1}}, duration_ms=4.5)
    out = trail.track("compute_total", lambda a, b: a + b, 3, 4, actor="bob")
    assert out == 7

    bob_events = trail.query(actor="bob")
    assert len(bob_events) == 1
    assert bob_events[0].action == "compute_total"
    exported = json.loads(trail.export_json())
    assert len(exported) == 2


# --- Edge cases ---
def test_edge_capacity_eviction_and_empty_summary():
    empty = AuditTrail(max_events=5)
    assert empty.summary()["total_events"] == 0
    assert empty.summary()["avg_duration_ms"] == 0.0

    bounded = AuditTrail(max_events=2)
    bounded.record("a1")
    bounded.record("a2")
    bounded.record("a3")
    events = bounded.query()
    assert [e.action for e in events] == ["a2", "a3"]


# --- Invalid inputs ---
def test_invalid_inputs_rejected():
    with pytest.raises(ValueError):
        AuditTrail(max_events=0)
    trail = AuditTrail()
    with pytest.raises(ValueError):
        trail.record("   ")
    with pytest.raises(ValueError):
        trail.record("op", status="unknown_status")
    with pytest.raises(ValueError):
        trail.record("op", duration_ms=-0.1)
    with pytest.raises(ValueError):
        trail.query(status="bogus")


# --- Error handling ---
def test_error_handling_track_logs_and_reraises_exception():
    trail = AuditTrail()

    def explode() -> None:
        raise KeyError("missing record")

    with pytest.raises(KeyError):
        trail.track("lookup", explode, actor="worker")

    errors = trail.query(status="error")
    assert len(errors) == 1
    assert errors[0].metadata["error_type"] == "KeyError"
    assert trail.summary()["by_status"]["error"] == 1
'''
            return header + body + regression_block

        if archetype == "rate_limiter":
            body = f'''
from {import_mod} import RateLimitExceeded, SlidingWindowRateLimiter


class FakeClock:
    def __init__(self, start: float = 0.0) -> None:
        self.now = start

    def __call__(self) -> float:
        return self.now

    def advance(self, seconds: float) -> None:
        self.now += seconds


# --- Normal use cases ---
def test_normal_quota_allowance_and_key_isolation():
    clock = FakeClock()
    limiter = SlidingWindowRateLimiter(limit=2, window_seconds=10.0, clock=clock)
    assert limiter.allow("tenant_a") is True
    assert limiter.remaining("tenant_a") == 1
    assert limiter.allow("tenant_a") is True
    assert limiter.allow("tenant_a") is False
    # Different key keeps independent quota
    assert limiter.allow("tenant_b") is True


# --- Edge cases ---
def test_edge_exact_window_expiration_and_reset():
    clock = FakeClock(100.0)
    limiter = SlidingWindowRateLimiter(limit=2, window_seconds=5.0, clock=clock)
    assert limiter.allow("k1") is True
    clock.advance(2.0)
    assert limiter.allow("k1") is True
    assert limiter.allow("k1") is False

    # Advance to exact expiration of first call (100.0 + 5.0 = 105.0)
    clock.advance(3.0)
    assert limiter.allow("k1") is True

    limiter.reset("k1")
    assert limiter.remaining("k1") == 2


# --- Invalid inputs ---
def test_invalid_inputs_rejected():
    with pytest.raises(ValueError):
        SlidingWindowRateLimiter(limit=0, window_seconds=5.0)
    with pytest.raises(ValueError):
        SlidingWindowRateLimiter(limit=5, window_seconds=-2.0)
    limiter = SlidingWindowRateLimiter(limit=2, window_seconds=5.0)
    with pytest.raises(ValueError):
        limiter.allow("")
    with pytest.raises(TypeError):
        limiter.guard("u1", "not_callable")  # type: ignore[arg-type]


# --- Error handling ---
def test_error_handling_check_and_guard_raise_rate_limit_exceeded():
    clock = FakeClock(10.0)
    limiter = SlidingWindowRateLimiter(limit=1, window_seconds=8.0, clock=clock)
    assert limiter.guard("api_user", lambda x: x + 1, 41) == 42
    clock.advance(2.0)
    with pytest.raises(RateLimitExceeded) as exc_info:
        limiter.guard("api_user", lambda x: x + 1, 1)
    assert exc_info.value.key == "api_user"
    assert abs(exc_info.value.retry_after - 6.0) < 1e-6
'''
            return header + body + regression_block

        if archetype == "query_paginator":
            body = f'''
from dataclasses import dataclass
from {import_mod} import filter_records, paginate_items, sort_records


@dataclass
class SampleRecord:
    id: int
    category: str
    score: int


# --- Normal use cases ---
def test_normal_filter_sort_and_pagination():
    records = [
        SampleRecord(1, "core", 30),
        SampleRecord(2, "core", 10),
        SampleRecord(3, "extra", 50),
        SampleRecord(4, "core", 20),
    ]
    page1 = paginate_items(records, page=1, page_size=2, filters={{"category": "core"}}, sort_by="score")
    assert page1.total_items == 3
    assert page1.total_pages == 2
    assert page1.has_prev is False
    assert page1.has_next is True
    assert [r.id for r in page1.items] == [2, 4]

    page2 = paginate_items(records, page=2, page_size=2, filters={{"category": "core"}}, sort_by="score")
    assert page2.has_prev is True
    assert page2.has_next is False
    assert [r.id for r in page2.items] == [1]


# --- Edge cases ---
def test_edge_empty_records_and_out_of_range_page():
    empty = paginate_items([], page=1, page_size=10)
    assert empty.total_items == 0
    assert empty.total_pages == 0
    assert empty.items == []
    assert empty.has_next is False
    assert empty.has_prev is False

    dict_records = [{{"name": "a"}}, {{"name": "b"}}]
    beyond = paginate_items(dict_records, page=5, page_size=2)
    assert beyond.items == []
    assert beyond.total_items == 2
    assert filter_records(dict_records, None) == dict_records


# --- Invalid inputs ---
def test_invalid_inputs_rejected():
    with pytest.raises(ValueError):
        paginate_items([1, 2], page=0, page_size=10)
    with pytest.raises(ValueError):
        paginate_items([1, 2], page=1, page_size=0)
    with pytest.raises(ValueError):
        paginate_items([1, 2], page=1, page_size=201)
    with pytest.raises(TypeError):
        filter_records(None)  # type: ignore[arg-type]


# --- Error handling ---
def test_error_handling_unknown_sort_field_raises():
    with pytest.raises(ValueError, match="Unknown sort field"):
        sort_records([{{"id": 1}}], sort_by="nonexistent_column")
'''
            return header + body + regression_block

        # input_guard
        body = f'''
from {import_mod} import InputValidationError, PayloadValidator, validate_and_call


# --- Normal use cases ---
def test_normal_validation_and_normalization():
    validator = (
        PayloadValidator()
        .add_rule("name", required=True, expected_type=str)
        .add_rule("count", required=True, expected_type=int, min_value=1, max_value=100)
        .add_rule("tier", required=False, choices=("free", "pro"))
    )
    raw = {{"name": "  Widget  ", "count": 5, "tier": "pro"}}
    clean = validator.validate(raw)
    assert clean["name"] == "Widget"
    assert raw["name"] == "  Widget  "  # caller dict not mutated
    assert validate_and_call(validator, raw, lambda d: d["count"] * 2) == 10


# --- Edge cases ---
def test_edge_boundaries_bool_as_int_and_strict_mode():
    validator = PayloadValidator(strict=True).add_rule("qty", expected_type=int, min_value=0, max_value=10)
    assert validator.validate({{"qty": 0}})["qty"] == 0
    assert validator.validate({{"qty": 10}})["qty"] == 10

    with pytest.raises(InputValidationError) as bool_err:
        validator.validate({{"qty": True}})
    assert any(i.field == "qty" for i in bool_err.value.issues)

    with pytest.raises(InputValidationError) as strict_err:
        validator.validate({{"qty": 5, "unexpected": 1}})
    assert any(i.field == "unexpected" for i in strict_err.value.issues)


# --- Invalid inputs ---
def test_invalid_inputs_rejected():
    validator = PayloadValidator().add_rule("name", expected_type=str)
    with pytest.raises(TypeError):
        validator.validate(["not", "a", "dict"])  # type: ignore[arg-type]
    with pytest.raises(ValueError):
        PayloadValidator().add_rule("x", min_value=10, max_value=5)
    with pytest.raises(TypeError):
        validate_and_call(validator, {{"name": "ok"}}, "not_callable")  # type: ignore[arg-type]


# --- Error handling ---
def test_error_handling_aggregates_all_field_issues():
    validator = (
        PayloadValidator()
        .add_rule("title", required=True, expected_type=str)
        .add_rule("priority", required=True, expected_type=int, min_value=1, max_value=5)
        .add_rule("code", required=True, validator=lambda v: str(v).startswith("CF-"))
    )
    with pytest.raises(InputValidationError) as exc_info:
        validator.validate({{"title": "   ", "priority": 99, "code": "BAD"}})
    fields = {{issue.field for issue in exc_info.value.issues}}
    assert fields == {{"title", "priority", "code"}}
'''
        return header + body + regression_block
