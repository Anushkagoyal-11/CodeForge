"""AI-powered and deterministic-fallback coding challenge generator."""

from __future__ import annotations

import hashlib
import json
import random
import re
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

from core.analyzer import ClassInfo, FunctionInfo, ModuleInfo, RepositoryAnalysis
from core.config import Config, get_config, get_logger

logger = get_logger(__name__)


class GenerationError(Exception):
    """Raised when AI or fallback generation fails."""


@dataclass
class Challenge:
    """Represents a realistic coding challenge derived from a repository."""

    id: str
    repo_id: str
    title: str
    problem_description: str
    business_context: str
    technical_requirements: List[str]
    acceptance_criteria: List[str]
    expected_behavior: str
    edge_cases: List[str]
    difficulty_level: str  # Beginner | Intermediate | Advanced
    estimated_completion_time: str
    relevant_files: List[str]
    generation_mode: str  # "llm" | "fallback"
    seed: Optional[int] = None
    archetype: str = "custom"
    target_module: str = ""
    target_symbol: str = ""
    spec_metadata: Dict[str, Any] = field(default_factory=dict)
    created_at: str = field(default_factory=lambda: datetime.now(timezone.utc).isoformat())

    def to_dict(self) -> Dict[str, Any]:
        return {
            "id": self.id,
            "repo_id": self.repo_id,
            "title": self.title,
            "problem_description": self.problem_description,
            "business_context": self.business_context,
            "technical_requirements": self.technical_requirements,
            "acceptance_criteria": self.acceptance_criteria,
            "expected_behavior": self.expected_behavior,
            "edge_cases": self.edge_cases,
            "difficulty_level": self.difficulty_level,
            "estimated_completion_time": self.estimated_completion_time,
            "relevant_files": self.relevant_files,
            "generation_mode": self.generation_mode,
            "seed": self.seed,
            "archetype": self.archetype,
            "target_module": self.target_module,
            "target_symbol": self.target_symbol,
            "spec_metadata": self.spec_metadata,
            "created_at": self.created_at,
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "Challenge":
        return cls(
            id=data["id"],
            repo_id=data["repo_id"],
            title=data["title"],
            problem_description=data["problem_description"],
            business_context=data["business_context"],
            technical_requirements=list(data.get("technical_requirements", [])),
            acceptance_criteria=list(data.get("acceptance_criteria", [])),
            expected_behavior=data["expected_behavior"],
            edge_cases=list(data.get("edge_cases", [])),
            difficulty_level=data.get("difficulty_level", "Intermediate"),
            estimated_completion_time=data.get("estimated_completion_time", "45-60 minutes"),
            relevant_files=list(data.get("relevant_files", [])),
            generation_mode=data.get("generation_mode", "fallback"),
            seed=data.get("seed"),
            archetype=data.get("archetype", "custom"),
            target_module=data.get("target_module", ""),
            target_symbol=data.get("target_symbol", ""),
            spec_metadata=dict(data.get("spec_metadata", {})),
            created_at=data.get("created_at", datetime.now(timezone.utc).isoformat()),
        )


def _detect_package_dir(analysis: RepositoryAnalysis) -> str:
    """Determine the primary Python package directory relative to repo root."""
    non_test = analysis.non_test_modules()
    for mod in non_test:
        parts = Path(mod.path).parts
        if len(parts) >= 2 and parts[0] not in {"tests", "test", "scripts", "docs"}:
            return parts[0]
    return ""


def _pick_target_symbol(mod: ModuleInfo) -> str:
    for cls in mod.classes:
        if not cls.name.startswith("_"):
            return cls.name
    for fn in mod.functions:
        if not fn.name.startswith("_"):
            return fn.name
    return Path(mod.path).stem


def _strip_json_fences(raw: str) -> str:
    text = raw.strip()
    if text.startswith("```"):
        text = re.sub(r"^```(?:json)?\s*", "", text)
        text = re.sub(r"\s*```$", "", text)
    return text.strip()


def call_openai_json(
    config: Config,
    system_prompt: str,
    user_prompt: str,
    seed: Optional[int] = None,
    temperature: float = 0.3,
) -> Dict[str, Any]:
    """Call OpenAI Chat Completions requesting structured JSON output."""
    if not config.has_openai_key:
        raise GenerationError("OPENAI_API_KEY is not configured.")

    try:
        from openai import OpenAI
    except ImportError as exc:
        raise GenerationError("The 'openai' Python package is not installed.") from exc

    kwargs: Dict[str, Any] = {"api_key": config.openai_api_key}
    if config.openai_base_url:
        kwargs["base_url"] = config.openai_base_url

    client = OpenAI(**kwargs)
    request_args: Dict[str, Any] = {
        "model": config.openai_model,
        "messages": [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt},
        ],
        "temperature": temperature,
        "response_format": {"type": "json_object"},
    }
    if seed is not None:
        request_args["seed"] = int(seed)

    try:
        response = client.chat.completions.create(**request_args)
    except Exception as exc:
        raise GenerationError(f"OpenAI API request failed: {exc}") from exc

    content = ""
    if response.choices and response.choices[0].message:
        content = response.choices[0].message.content or ""

    if not content.strip():
        raise GenerationError("OpenAI API returned an empty response.")

    cleaned = _strip_json_fences(content)
    try:
        parsed = json.loads(cleaned)
    except json.JSONDecodeError as exc:
        raise GenerationError(f"AI returned invalid JSON: {exc}") from exc

    if not isinstance(parsed, dict):
        raise GenerationError("AI response JSON root must be an object.")
    return parsed


class ChallengeGenerator:
    """Generates realistic, repository-specific coding challenges."""

    def __init__(self, config: Optional[Config] = None) -> None:
        self.config = config or get_config()

    def generate(
        self,
        analysis: RepositoryAnalysis,
        count: int = 3,
        seed: Optional[int] = 42,
        mode: str = "auto",
    ) -> List[Challenge]:
        """Generate `count` distinct challenges for the analyzed repository.

        mode:
            - "auto": use OpenAI if OPENAI_API_KEY is configured, otherwise deterministic fallback
            - "llm": require OpenAI API
            - "fallback": force deterministic AST-driven fallback generator
        """
        non_test = analysis.non_test_modules()
        if not non_test:
            raise GenerationError(
                "No non-test Python modules were detected in this repository to base challenges on."
            )

        use_llm = False
        if mode == "llm":
            if not self.config.has_openai_key:
                raise GenerationError(
                    "LLM mode selected, but OPENAI_API_KEY is not set in environment variables."
                )
            use_llm = True
        elif mode == "auto":
            use_llm = self.config.has_openai_key
        elif mode != "fallback":
            raise GenerationError(f"Unsupported generation mode: {mode}")

        if use_llm:
            challenges = self._generate_with_llm(analysis, count=count, seed=seed)
        else:
            challenges = self._generate_deterministic_fallback(analysis, count=count, seed=seed)
        return self._apply_verification_gates(challenges, analysis)

    @staticmethod
    def _apply_verification_gates(
        challenges: List[Challenge], analysis: RepositoryAnalysis
    ) -> List[Challenge]:
        from services.challenge_generation.verifier import ChallengeVerificationGate

        gate = ChallengeVerificationGate()
        verified: List[Challenge] = []
        for ch in challenges:
            summary = gate.verify(ch, analysis, existing_challenges=verified)
            ch.spec_metadata["verification"] = summary.to_dict()
            verified.append(ch)
        return verified

    def _generate_with_llm(
        self,
        analysis: RepositoryAnalysis,
        count: int,
        seed: Optional[int],
    ) -> List[Challenge]:
        context = analysis.build_prompt_context(max_source_chars=16000)
        system_prompt = (
            "You are a principal software engineer designing realistic, repository-grounded "
            "coding challenges for engineering assessments. Every challenge MUST directly build "
            "upon actual modules, classes, and functions in the provided codebase. Do NOT invent "
            "generic LeetCode puzzles unrelated to the repository. Return strict JSON."
        )
        user_prompt = f"""Analyze the repository below and generate {count} distinct, realistic software engineering coding challenges.
Spread difficulties across Beginner, Intermediate, and Advanced where appropriate, and target different parts of the codebase.

Return a JSON object with a single key "challenges", containing a list of {count} objects. Each object MUST include:
- "title": string (concise, specific to the codebase)
- "problem_description": string (detailed task grounded in actual files/symbols)
- "business_context": string (why a product/engineering team needs this)
- "technical_requirements": list of 3-6 concrete strings mentioning exact module/class/function names
- "acceptance_criteria": list of 3-5 verifiable outcomes
- "expected_behavior": string (exact inputs, outputs, and error behavior)
- "edge_cases": list of 3-5 edge cases
- "difficulty_level": "Beginner" | "Intermediate" | "Advanced"
- "estimated_completion_time": string (e.g. "45-60 minutes")
- "relevant_files": list of existing file paths from the repository
- "target_module": primary existing module path
- "target_symbol": primary class or function name

Repository Context:
{context}
"""
        last_error: Optional[Exception] = None
        for attempt in range(2):
            try:
                payload = call_openai_json(
                    self.config,
                    system_prompt=system_prompt,
                    user_prompt=user_prompt,
                    seed=seed,
                    temperature=0.35 if attempt == 0 else 0.15,
                )
                raw_items = payload.get("challenges")
                if not isinstance(raw_items, list) or not raw_items:
                    raise GenerationError("AI JSON missing non-empty 'challenges' list.")

                challenges: List[Challenge] = []
                for idx, item in enumerate(raw_items[:count]):
                    challenges.append(self._validate_llm_item(item, analysis, seed, idx))
                return challenges
            except GenerationError as exc:
                last_error = exc
                logger.warning("LLM challenge generation attempt %d failed: %s", attempt + 1, exc)

        raise GenerationError(f"Failed to generate challenges via OpenAI: {last_error}")

    @staticmethod
    def _validate_llm_item(
        item: Dict[str, Any],
        analysis: RepositoryAnalysis,
        seed: Optional[int],
        idx: int,
    ) -> Challenge:
        if not isinstance(item, dict):
            raise GenerationError(f"Challenge item {idx} is not a JSON object.")

        required = ("title", "problem_description", "business_context", "expected_behavior")
        for key in required:
            if not str(item.get(key, "")).strip():
                raise GenerationError(f"Challenge item {idx} missing required field '{key}'.")

        difficulty = str(item.get("difficulty_level", "Intermediate")).strip().title()
        if difficulty not in {"Beginner", "Intermediate", "Advanced"}:
            difficulty = "Intermediate"

        relevant = [
            str(p) for p in item.get("relevant_files", []) if isinstance(p, str) and p.strip()
        ]
        if not relevant and analysis.important_files:
            relevant = [analysis.important_files[0]]

        repo_hash = hashlib.sha1(analysis.repo_id.encode("utf-8")).hexdigest()[:6]
        cid = f"chg-{repo_hash}-{uuid.uuid4().hex[:8]}"
        return Challenge(
            id=cid,
            repo_id=analysis.repo_id,
            title=str(item["title"]).strip(),
            problem_description=str(item["problem_description"]).strip(),
            business_context=str(item["business_context"]).strip(),
            technical_requirements=[
                str(x).strip() for x in item.get("technical_requirements", []) if str(x).strip()
            ],
            acceptance_criteria=[
                str(x).strip() for x in item.get("acceptance_criteria", []) if str(x).strip()
            ],
            expected_behavior=str(item["expected_behavior"]).strip(),
            edge_cases=[str(x).strip() for x in item.get("edge_cases", []) if str(x).strip()],
            difficulty_level=difficulty,
            estimated_completion_time=str(
                item.get("estimated_completion_time", "45-60 minutes")
            ).strip(),
            relevant_files=relevant,
            generation_mode="llm",
            seed=seed,
            archetype="llm_custom",
            target_module=str(item.get("target_module") or relevant[0]),
            target_symbol=str(item.get("target_symbol") or ""),
        )

    def _generate_deterministic_fallback(
        self,
        analysis: RepositoryAnalysis,
        count: int,
        seed: Optional[int],
    ) -> List[Challenge]:
        """Deterministic AST-grounded challenge generator requiring no external API key."""
        effective_seed = 42 if seed is None else int(seed)
        rng = random.Random(effective_seed)

        non_test = analysis.non_test_modules()
        pkg_dir = _detect_package_dir(analysis)
        prefix = f"{pkg_dir}/" if pkg_dir else ""

        # Prefer substantial non-__init__ modules first, then fallback to any non-test module
        rich_modules = [
            m for m in non_test if Path(m.path).name != "__init__.py" and (m.classes or m.functions)
        ] or non_test

        archetypes = [
            "ttl_cache",
            "batch_runner",
            "audit_trail",
            "rate_limiter",
            "query_paginator",
            "input_guard",
        ]
        # Deterministic permutation driven by seed so different seeds explore different orderings
        ordered_archetypes = list(archetypes)
        rng.shuffle(ordered_archetypes)

        ordered_modules = list(rich_modules)
        rng.shuffle(ordered_modules)

        challenges: List[Challenge] = []
        for idx in range(count):
            arch = ordered_archetypes[idx % len(ordered_archetypes)]
            mod = ordered_modules[idx % len(ordered_modules)]
            symbol = _pick_target_symbol(mod)
            variant_num = idx // len(ordered_archetypes) + 1
            challenge = self._build_archetype_challenge(
                analysis=analysis,
                mod=mod,
                symbol=symbol,
                archetype=arch,
                pkg_prefix=prefix,
                seed=effective_seed,
                index=idx,
                variant_num=variant_num,
            )
            challenges.append(challenge)

        logger.info(
            "Generated %d deterministic fallback challenges for '%s' (seed=%s)",
            len(challenges),
            analysis.repo_name,
            effective_seed,
        )
        return challenges

    @staticmethod
    def _build_archetype_challenge(
        analysis: RepositoryAnalysis,
        mod: ModuleInfo,
        symbol: str,
        archetype: str,
        pkg_prefix: str,
        seed: int,
        index: int,
        variant_num: int,
    ) -> Challenge:
        repo_name = analysis.repo_name
        repo_hash = hashlib.sha1(analysis.repo_id.encode("utf-8")).hexdigest()[:6]
        cid = f"chg-{repo_hash}-{seed}-{index + 1}-{archetype[:6]}"
        suffix = f" (Variant {variant_num})" if variant_num > 1 else ""
        mod_stem = Path(mod.path).stem

        if archetype == "ttl_cache":
            new_file = f"{pkg_prefix}cache_layer.py"
            title = f"Add Bounded TTL Result Cache for `{symbol}` in `{mod_stem}`{suffix}"
            problem = (
                f"Operations involving `{symbol}` in `{mod.path}` currently recompute or re-fetch "
                f"results on every invocation. Implement a thread-safe, bounded TTL cache module "
                f"(`{new_file}`) featuring `TTLCache` and a `cached_call` helper that integrates "
                f"with `{mod.path}` while preserving existing `{symbol}` behavior."
            )
            business = (
                f"Teams using `{repo_name}` experience redundant latency and repeated compute cost "
                f"when `{symbol}` is queried repeatedly with identical arguments."
            )
            tech_reqs = [
                f"Create `{new_file}` exposing `TTLCache(max_size: int = 128, ttl_seconds: float = 60.0, clock=time.monotonic)`.",
                "Support `get(key)`, `set(key, value)`, `invalidate(key)`, `clear()`, and `stats() -> dict` returning hits, misses, evictions, and size.",
                "Implement LRU/oldest-entry eviction when `max_size` is reached and automatic expiry when `clock() - inserted_at >= ttl_seconds`.",
                f"Expose `wrap_target(fn)` / `cached_execution` so `{mod.path}::{symbol}` or any deterministic callable can be memoized without altering its signature.",
                "Validate constructor and method arguments (`max_size > 0`, `ttl_seconds > 0`, hashable keys or normalized key generation).",
            ]
            acceptance = [
                "Repeated calls with identical arguments within TTL return cached results and increment `hits`.",
                "Expired entries are recomputed after TTL elapses without stale reads.",
                "Capacity overflow evicts the least-recently-used entry and increments `evictions`.",
                "Existing functions and classes in `{}` continue to pass all regression checks.".format(mod.path),
            ]
            expected = (
                "`TTLCache.get` returns cached value on hit and `None` (or sentinel default) on miss; "
                "invalid `max_size <= 0` or `ttl_seconds <= 0` raises `ValueError`."
            )
            edge_cases = [
                "Zero or negative `max_size` or `ttl_seconds` raises `ValueError`.",
                "Caching explicit `None` or falsy values (`0`, `False`, `[]`) still registers as a cache hit.",
                "Eviction order updates when an existing key is read via `get`.",
                "Clock advancing right at exact TTL boundary (`elapsed == ttl_seconds`) expires the entry.",
            ]
            difficulty = "Intermediate"
            est_time = "45-60 minutes"

        elif archetype == "batch_runner":
            new_file = f"{pkg_prefix}batch_runner.py"
            title = f"Build Fault-Tolerant Batch Runner & Retry Pipeline for `{symbol}`{suffix}"
            problem = (
                f"Currently `{mod.path}` processes single items via `{symbol}`, forcing callers to "
                f"write ad-hoc loops without retry logic or partial-failure reporting. Build "
                f"`{new_file}` providing `BatchItemResult`, `BatchSummary`, and `BatchRunner` "
                f"to execute batches safely against `{mod.path}` callables."
            )
            business = (
                f"Production workflows in `{repo_name}` need bulk processing over `{mod_stem}` "
                f"operations so one malformed record does not abort an entire job."
            )
            tech_reqs = [
                f"Create `{new_file}` with `BatchRunner(handler, max_retries: int = 1, stop_on_error: bool = False)`.",
                "Expose `run(items: Iterable[Any]) -> BatchSummary` capturing `total`, `succeeded`, `failed`, and per-item `BatchItemResult` objects.",
                "Retry transient failures up to `max_retries` times before recording the final error message.",
                "Support `stop_on_error=True` to halt remaining items immediately when an item fails after retries.",
                f"Include a convenience factory `build_{mod_stem}_batch_runner(handler)` compatible with `{mod.path}::{symbol}`.",
            ]
            acceptance = [
                "Valid batches return `succeeded == len(items)` and preserve input ordering in `results`.",
                "Mixed valid/invalid items record failures per index while continuing processing when `stop_on_error=False`.",
                "Transient errors succeed when a retry passes within `max_retries`.",
                "Existing `{}` behavior remains completely unaffected.".format(mod.path),
            ]
            expected = (
                "`BatchRunner.run(items)` returns a `BatchSummary` with `success_rate` and detailed "
                "per-item statuses; invalid configuration (`max_retries < 0` or non-callable `handler`) raises `ValueError`/`TypeError`."
            )
            edge_cases = [
                "Empty iterable produces `total=0, succeeded=0, failed=0, success_rate=1.0`.",
                "Passing `None` or a raw string/dict instead of a list of items is handled cleanly or rejected with `TypeError`.",
                "Negative `max_retries` raises `ValueError` at initialization.",
                "`stop_on_error=True` leaves subsequent items marked as skipped or unexecuted.",
            ]
            difficulty = "Intermediate"
            est_time = "50-70 minutes"

        elif archetype == "audit_trail":
            new_file = f"{pkg_prefix}audit_trail.py"
            title = f"Implement Structured Audit Trail & Metrics Hook for `{symbol}`{suffix}"
            problem = (
                f"`{mod.path}` lacks structured observability around `{symbol}` executions. "
                f"Implement `{new_file}` with an `AuditEvent` dataclass and `AuditTrail` recorder "
                f"that logs action outcomes, execution durations, metadata filtering, and JSON export."
            )
            business = (
                f"Operators of `{repo_name}` require an auditable event log for `{mod_stem}` "
                f"actions to debug production incidents and produce compliance summaries."
            )
            tech_reqs = [
                f"Create `{new_file}` defining `AuditEvent` and `AuditTrail(max_events: int = 1000)`.",
                "Provide `record(action: str, status: str = 'success', actor: str = 'system', metadata: Optional[dict] = None, duration_ms: float = 0.0)`.",
                "Provide `track(action: str, fn, *args, **kwargs)` to execute a callable (such as a `{}` helper), record latency and success/error status, and re-raise exceptions after recording.".format(symbol),
                "Support `query(status=None, action=None, actor=None)`, `summary() -> dict`, and `export_json() -> str`.",
                "Validate allowed statuses (`'success'`, `'error'`, `'warning'`) and non-empty action names.",
            ]
            acceptance = [
                "Tracked callables return their normal result while appending a timed `AuditEvent`.",
                "Exceptions raised inside `track()` are recorded as `'error'` events and propagated to callers.",
                "`query()` filters accurately by status, action, and actor.",
                "Bounded `max_events` evicts oldest events without exceeding capacity.",
            ]
            expected = (
                "`AuditTrail` captures structured events with ISO timestamps, computes accurate `summary()` counts, "
                "and raises `ValueError` on empty actions, negative durations, or unknown status values."
            )
            edge_cases = [
                "Empty or whitespace-only `action` raises `ValueError`.",
                "Unknown `status` outside `{success, error, warning}` raises `ValueError`.",
                "Negative `duration_ms` or `max_events <= 0` raises `ValueError`.",
                "Recording more than `max_events` retains only the newest `max_events` records.",
            ]
            difficulty = "Beginner"
            est_time = "35-50 minutes"

        elif archetype == "rate_limiter":
            new_file = f"{pkg_prefix}rate_limiter.py"
            title = f"Add Sliding-Window Quota & Rate Limiter for `{symbol}`{suffix}"
            problem = (
                f"Requests routed to `{symbol}` in `{mod.path}` have no per-client throttling. "
                f"Implement `{new_file}` with `RateLimitExceeded` and `SlidingWindowRateLimiter` "
                f"to enforce configurable per-key request quotas over a rolling time window."
            )
            business = (
                f"To protect `{repo_name}` services from bursts or noisy tenants hitting `{mod_stem}`, "
                f"engineering needs deterministic rate limiting with clear retry-after diagnostics."
            )
            tech_reqs = [
                f"Create `{new_file}` with `SlidingWindowRateLimiter(limit: int, window_seconds: float, clock=time.monotonic)`.",
                "Implement `allow(key: str) -> bool`, `check(key: str) -> None` (raising `RateLimitExceeded` with `retry_after`), `remaining(key: str) -> int`, and `reset(key: Optional[str] = None)`.",
                "Include a `guard(key: str, fn, *args, **kwargs)` helper to protect calls targeting `{}`.".format(symbol),
                "Prune expired timestamps outside `[now - window_seconds, now]` accurately using the injected clock.",
                "Reject empty keys and non-positive `limit` / `window_seconds` with `ValueError`.",
            ]
            acceptance = [
                "Up to `limit` calls within `window_seconds` succeed; the `(limit + 1)`-th call is blocked.",
                "Once the time window advances past old timestamps, quota becomes available again.",
                "`RateLimitExceeded` exposes `key` and non-negative `retry_after` seconds.",
                "Isolated keys do not consume each other's quota.",
            ]
            expected = (
                "`allow(key)` returns `True` while remaining quota > 0 and `False` once exhausted; "
                "`check(key)` raises `RateLimitExceeded` when quota is exhausted."
            )
            edge_cases = [
                "`limit <= 0` or `window_seconds <= 0` raises `ValueError`.",
                "Empty or non-string `key` raises `ValueError`.",
                "Exact boundary expiration (`now - oldest == window_seconds`) frees the slot.",
                "`reset(None)` clears all keys while `reset(key)` clears only that key.",
            ]
            difficulty = "Intermediate"
            est_time = "45-60 minutes"

        elif archetype == "query_paginator":
            new_file = f"{pkg_prefix}query_paginator.py"
            title = f"Build Filtering, Sorting & Cursor/Page Paginator for `{mod_stem}`{suffix}"
            problem = (
                f"Data produced by `{mod.path}` (`{symbol}`) lacks standardized filtering, sorting, "
                f"and bounded pagination. Implement `{new_file}` exposing `PageResult` and `paginate_items` "
                f"plus attribute/dict-safe filtering and sorting helpers."
            )
            business = (
                f"Consumers of `{repo_name}` need predictable paginated payloads and safe multi-field "
                f"filtering without loading unbounded collections or crashing on missing fields."
            )
            tech_reqs = [
                f"Create `{new_file}` with `PageResult` dataclass (`items`, `page`, `page_size`, `total_items`, `total_pages`, `has_next`, `has_prev`).",
                "Implement `filter_records(records, filters: Optional[dict] = None)` supporting both dictionaries and objects/dataclasses.",
                "Implement `sort_records(records, sort_by: Optional[str] = None, descending: bool = False)` handling missing attributes cleanly.",
                "Implement `paginate_items(records, page: int = 1, page_size: int = 20, filters=None, sort_by=None, descending=False) -> PageResult`.",
                "Validate `page >= 1` and `1 <= page_size <= 200`.",
            ]
            acceptance = [
                "Pagination metadata (`total_pages`, `has_next`, `has_prev`) is exact across boundary page sizes.",
                "Filters and sorting work uniformly on dicts and Python objects from `{}`.".format(mod.path),
                "Out-of-range page numbers beyond `total_pages` return an empty `items` list rather than crashing.",
                "Invalid `page < 1` or `page_size <= 0` raises `ValueError`.",
            ]
            expected = (
                "`paginate_items` returns a structured `PageResult` slice with accurate totals and navigation flags."
            )
            edge_cases = [
                "Empty input sequence yields `total_items=0, total_pages=0, items=[], has_next=False, has_prev=False`.",
                "`page < 1`, `page_size < 1`, or `page_size > 200` raises `ValueError`.",
                "Sorting by an unknown field raises `ValueError` rather than silent corruption.",
                "Filtering with `None` or empty dict returns all records unchanged.",
            ]
            difficulty = "Beginner"
            est_time = "35-45 minutes"

        else:  # input_guard
            new_file = f"{pkg_prefix}input_guard.py"
            title = f"Create Schema & Boundary Input Validator for `{mod_stem}` Payloads{suffix}"
            problem = (
                f"Inputs entering `{mod.path}` (`{symbol}`) need centralized validation and normalization "
                f"before core logic runs. Implement `{new_file}` with `ValidationIssue`, `InputValidationError`, "
                f"and `PayloadValidator` supporting type, range, required-field, and custom predicate rules."
            )
            business = (
                f"Preventing malformed payloads from reaching `{repo_name}` domain logic reduces runtime "
                f"exceptions and provides actionable field-level error diagnostics."
            )
            tech_reqs = [
                f"Create `{new_file}` defining `ValidationIssue(field, message)`, `InputValidationError(issues)`, and `PayloadValidator`.",
                "Support fluent or declarative field rules: `add_rule(field, required=True, expected_type=None, min_value=None, max_value=None, choices=None, validator=None)`.",
                "Implement `validate(payload: dict) -> dict` returning a shallow-copied normalized payload or raising `InputValidationError` collecting ALL failing fields.",
                "Support string stripping (`strip_strings=True`) and rejecting non-dict payloads with `TypeError`.",
                f"Provide `validate_and_call(validator, payload, fn)` to guard invocations into `{mod.path}::{symbol}`.",
            ]
            acceptance = [
                "Valid payloads pass validation and return cleaned values without mutating the caller's dict.",
                "Multiple invalid fields are aggregated into `InputValidationError.issues` in one pass.",
                "Custom predicate validators and choice constraints enforce domain invariants.",
                "Existing functionality in `{}` remains intact.".format(mod.path),
            ]
            expected = (
                "`PayloadValidator.validate(payload)` returns a validated dict on success and raises "
                "`InputValidationError` containing all `ValidationIssue` entries when constraints fail."
            )
            edge_cases = [
                "Passing a non-dict (`None`, list, str) to `validate` raises `TypeError`.",
                "Blank whitespace string on a required string field fails validation after stripping.",
                "Numeric boundary checks enforce `min_value <= val <= max_value` inclusively (rejecting `bool` as `int`).",
                "Unknown extra keys are preserved unless `strict=True`, in which case extra keys raise a validation issue.",
            ]
            difficulty = "Advanced"
            est_time = "55-75 minutes"

        relevant = [mod.path]
        if analysis.test_files:
            relevant.append(analysis.test_files[0])

        return Challenge(
            id=cid,
            repo_id=analysis.repo_id,
            title=title,
            problem_description=problem,
            business_context=business,
            technical_requirements=tech_reqs,
            acceptance_criteria=acceptance,
            expected_behavior=expected,
            edge_cases=edge_cases,
            difficulty_level=difficulty,
            estimated_completion_time=est_time,
            relevant_files=relevant,
            generation_mode="fallback",
            seed=seed,
            archetype=archetype,
            target_module=mod.path,
            target_symbol=symbol,
            spec_metadata={"target_file": new_file, "pkg_prefix": pkg_prefix},
        )
