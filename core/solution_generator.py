"""Reference solution generator (OpenAI LLM and deterministic fallback)."""

from __future__ import annotations

import ast
import difflib
import json
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

from core.analyzer import RepositoryAnalysis
from core.challenge_generator import Challenge, GenerationError, call_openai_json
from core.config import Config, get_config, get_logger, is_secret_filename, redact_secrets

logger = get_logger(__name__)


@dataclass
class FileChange:
    """Represents a single file creation or modification in a reference solution."""

    path: str
    action: str  # "create" | "modify"
    content: str
    original_content: str = ""
    diff: str = ""

    def to_dict(self) -> Dict[str, Any]:
        return {
            "path": self.path,
            "action": self.action,
            "content": self.content,
            "original_content": self.original_content,
            "diff": self.diff,
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "FileChange":
        return cls(
            path=data["path"],
            action=data.get("action", "create"),
            content=data["content"],
            original_content=data.get("original_content", ""),
            diff=data.get("diff", ""),
        )


@dataclass
class ReferenceSolution:
    """Working reference implementation for a coding challenge."""

    challenge_id: str
    explanation: str
    file_changes: List[FileChange] = field(default_factory=list)
    generation_mode: str = "fallback"
    created_at: str = field(default_factory=lambda: datetime.now(timezone.utc).isoformat())

    def to_dict(self) -> Dict[str, Any]:
        return {
            "challenge_id": self.challenge_id,
            "explanation": self.explanation,
            "file_changes": [fc.to_dict() for fc in self.file_changes],
            "generation_mode": self.generation_mode,
            "created_at": self.created_at,
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "ReferenceSolution":
        return cls(
            challenge_id=data["challenge_id"],
            explanation=data.get("explanation", ""),
            file_changes=[FileChange.from_dict(fc) for fc in data.get("file_changes", [])],
            generation_mode=data.get("generation_mode", "fallback"),
            created_at=data.get("created_at", datetime.now(timezone.utc).isoformat()),
        )


def validate_relative_path(rel_path: str) -> str:
    """Ensure a generated file path cannot escape the repository root."""
    cleaned = (rel_path or "").strip().replace("\\", "/")
    if not cleaned or cleaned.startswith("/"):
        raise GenerationError(f"Unsafe or empty file path in solution: {rel_path}")
    parts = Path(cleaned).parts
    if ".." in parts or ".git" in parts or ":" in parts[0]:
        raise GenerationError(f"Path traversal or restricted directory in solution path: {rel_path}")
    if is_secret_filename(parts[-1]):
        raise GenerationError(f"Refusing to write secret-like filename: {rel_path}")
    return Path(*parts).as_posix()


def compute_diff(path: str, original: str, updated: str) -> str:
    """Produce a readable unified diff string."""
    diff_lines = difflib.unified_diff(
        original.splitlines(keepends=True),
        updated.splitlines(keepends=True),
        fromfile=f"a/{path}",
        tofile=f"b/{path}",
    )
    return "".join(diff_lines)


class SolutionGenerator:
    """Generates reference implementations without modifying the source repository."""

    def __init__(self, config: Optional[Config] = None) -> None:
        self.config = config or get_config()

    def generate(
        self,
        challenge: Challenge,
        analysis: RepositoryAnalysis,
        mode: str = "auto",
    ) -> ReferenceSolution:
        use_llm = (
            challenge.generation_mode == "llm" and self.config.has_openai_key and mode != "fallback"
        )
        if mode == "llm":
            if not self.config.has_openai_key:
                raise GenerationError("LLM mode requested, but OPENAI_API_KEY is not configured.")
            use_llm = True

        if use_llm:
            return self._generate_with_llm(challenge, analysis)
        return self._generate_deterministic_fallback(challenge, analysis)

    def _generate_with_llm(
        self, challenge: Challenge, analysis: RepositoryAnalysis
    ) -> ReferenceSolution:
        root = Path(analysis.root_path)
        relevant_contents: List[str] = []
        for rel in challenge.relevant_files[:5]:
            fp = root / rel
            if fp.is_file() and not is_secret_filename(fp.name):
                raw = fp.read_text(encoding="utf-8", errors="replace")[:8000]
                relevant_contents.append(f"--- EXISTING FILE: {rel} ---\n{redact_secrets(raw)}")

        system_prompt = (
            "You are a senior software engineer implementing a clean, production-grade reference "
            "solution for a codebase-specific coding challenge. Respect existing architecture, "
            "typing, and conventions. Do NOT break existing public APIs or unrelated tests. "
            "Return strict JSON."
        )
        user_prompt = f"""Implement a working reference solution for this challenge.

Challenge Specification:
{json.dumps(challenge.to_dict(), indent=2)}

Repository Context:
{analysis.build_prompt_context(max_source_chars=8000)}

Relevant File Contents:
{chr(10).join(relevant_contents)}

Return a JSON object with:
- "explanation": string explaining architectural decisions, integration points, and edge-case handling
- "file_changes": list of objects, each with:
  - "path": relative path from repository root
  - "action": "create" or "modify"
  - "content": complete updated file content (never partial snippets or placeholders)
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
                explanation = str(payload.get("explanation", "")).strip()
                raw_changes = payload.get("file_changes")
                if not isinstance(raw_changes, list) or not raw_changes:
                    raise GenerationError("AI solution missing non-empty 'file_changes' list.")

                changes: List[FileChange] = []
                for item in raw_changes:
                    rel_path = validate_relative_path(str(item.get("path", "")))
                    content = str(item.get("content", ""))
                    if not content.strip():
                        raise GenerationError(f"Generated empty content for '{rel_path}'.")
                    if rel_path.endswith(".py"):
                        try:
                            ast.parse(content, filename=rel_path)
                        except SyntaxError as exc:
                            raise GenerationError(
                                f"Syntax error in generated '{rel_path}' line {exc.lineno}: {exc.msg}"
                            ) from exc

                    existing_file = root / rel_path
                    original = ""
                    action = "create"
                    if existing_file.is_file():
                        original = existing_file.read_text(encoding="utf-8", errors="replace")
                        action = "modify"
                    diff = compute_diff(rel_path, original, content)
                    changes.append(
                        FileChange(
                            path=rel_path,
                            action=action,
                            content=content,
                            original_content=original,
                            diff=diff,
                        )
                    )

                return ReferenceSolution(
                    challenge_id=challenge.id,
                    explanation=explanation or "Reference implementation generated via OpenAI.",
                    file_changes=changes,
                    generation_mode="llm",
                )
            except GenerationError as exc:
                last_error = exc
                logger.warning("LLM solution generation attempt %d failed: %s", attempt + 1, exc)

        raise GenerationError(f"Failed to generate reference solution via OpenAI: {last_error}")

    def _generate_deterministic_fallback(
        self, challenge: Challenge, analysis: RepositoryAnalysis
    ) -> ReferenceSolution:
        root = Path(analysis.root_path)
        pkg_prefix = challenge.spec_metadata.get("pkg_prefix", "")
        target_file = challenge.spec_metadata.get("target_file")
        if not target_file:
            target_file = f"{pkg_prefix}codeforge_feature.py"

        rel_path = validate_relative_path(target_file)
        archetype = challenge.archetype
        target_mod = challenge.target_module or (
            analysis.important_files[0] if analysis.important_files else ""
        )
        target_sym = challenge.target_symbol or "target_component"

        code, explanation = self._build_archetype_code(
            archetype=archetype,
            target_module=target_mod,
            target_symbol=target_sym,
            challenge_title=challenge.title,
        )

        # Syntax verify every generated python file
        ast.parse(code, filename=rel_path)

        original = ""
        existing_file = root / rel_path
        action = "create"
        if existing_file.is_file():
            original = existing_file.read_text(encoding="utf-8", errors="replace")
            action = "modify"

        changes = [
            FileChange(
                path=rel_path,
                action=action,
                content=code,
                original_content=original,
                diff=compute_diff(rel_path, original, code),
            )
        ]

        # Ensure parent package __init__.py exists if needed
        parent_rel = Path(rel_path).parent
        if str(parent_rel) not in {".", ""}:
            init_rel = (parent_rel / "__init__.py").as_posix()
            if not (root / init_rel).exists():
                init_code = '"""Package initialization."""\n'
                changes.append(
                    FileChange(
                        path=init_rel,
                        action="create",
                        content=init_code,
                        original_content="",
                        diff=compute_diff(init_rel, "", init_code),
                    )
                )

        return ReferenceSolution(
            challenge_id=challenge.id,
            explanation=explanation,
            file_changes=changes,
            generation_mode="fallback",
        )

    @staticmethod
    def _build_archetype_code(
        archetype: str,
        target_module: str,
        target_symbol: str,
        challenge_title: str,
    ) -> tuple[str, str]:
        if archetype == "ttl_cache":
            code = f'''"""Bounded thread-safe TTL cache extension for {target_module} ({target_symbol})."""

from __future__ import annotations

import functools
import threading
import time
from collections import OrderedDict
from typing import Any, Callable, Dict, Hashable, Optional, Tuple, TypeVar

_MISSING = object()
T = TypeVar("T")


class TTLCache:
    """Thread-safe bounded LRU cache with per-entry time-to-live expiration."""

    def __init__(
        self,
        max_size: int = 128,
        ttl_seconds: float = 60.0,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        if isinstance(max_size, bool) or not isinstance(max_size, int) or max_size <= 0:
            raise ValueError("max_size must be a positive integer.")
        if isinstance(ttl_seconds, bool) or not isinstance(ttl_seconds, (int, float)) or ttl_seconds <= 0:
            raise ValueError("ttl_seconds must be a positive number.")
        if not callable(clock):
            raise TypeError("clock must be callable.")

        self.max_size = max_size
        self.ttl_seconds = float(ttl_seconds)
        self._clock = clock
        self._lock = threading.RLock()
        self._entries: "OrderedDict[Hashable, Tuple[float, Any]]" = OrderedDict()
        self._hits = 0
        self._misses = 0
        self._evictions = 0

    @staticmethod
    def _validate_key(key: Any) -> Hashable:
        try:
            hash(key)
        except TypeError as exc:
            raise TypeError(f"Cache key must be hashable, got {{type(key).__name__}}.") from exc
        return key

    def get(self, key: Hashable, default: Any = None) -> Any:
        """Retrieve a non-expired cached value, or return `default` on miss."""
        validated = self._validate_key(key)
        with self._lock:
            item = self._entries.get(validated, _MISSING)
            if item is _MISSING:
                self._misses += 1
                return default
            created_at, value = item
            if (self._clock() - created_at) >= self.ttl_seconds:
                del self._entries[validated]
                self._misses += 1
                return default
            self._entries.move_to_end(validated)
            self._hits += 1
            return value

    def contains(self, key: Hashable) -> bool:
        """Check if a valid unexpired entry exists for `key` without modifying hit stats."""
        validated = self._validate_key(key)
        with self._lock:
            item = self._entries.get(validated, _MISSING)
            if item is _MISSING:
                return False
            created_at, _ = item
            if (self._clock() - created_at) >= self.ttl_seconds:
                del self._entries[validated]
                return False
            return True

    def set(self, key: Hashable, value: Any) -> None:
        """Insert or update a cached entry, evicting the LRU item if at capacity."""
        validated = self._validate_key(key)
        with self._lock:
            now = self._clock()
            if validated in self._entries:
                self._entries[validated] = (now, value)
                self._entries.move_to_end(validated)
                return
            if len(self._entries) >= self.max_size:
                self._entries.popitem(last=False)
                self._evictions += 1
            self._entries[validated] = (now, value)

    def invalidate(self, key: Hashable) -> bool:
        """Remove a specific key from cache. Returns True if removed."""
        validated = self._validate_key(key)
        with self._lock:
            if validated in self._entries:
                del self._entries[validated]
                return True
            return False

    def clear(self) -> None:
        """Remove all entries and reset cache contents."""
        with self._lock:
            self._entries.clear()

    def stats(self) -> Dict[str, int]:
        """Return cache operational metrics."""
        with self._lock:
            return {{
                "hits": self._hits,
                "misses": self._misses,
                "evictions": self._evictions,
                "size": len(self._entries),
            }}


def make_cache_key(args: Tuple[Any, ...], kwargs: Dict[str, Any]) -> Tuple[Any, ...]:
    """Build a deterministic hashable cache key from call arguments."""
    try:
        kw_items = tuple(sorted(kwargs.items()))
        key = (args, kw_items)
        hash(key)
        return key
    except TypeError:
        return (repr(args), repr(sorted(kwargs.items())))


def cached_execution(cache: TTLCache) -> Callable[[Callable[..., T]], Callable[..., T]]:
    """Decorator wrapping callables such as {target_symbol} with bounded TTL caching."""
    if not isinstance(cache, TTLCache):
        raise TypeError("cache must be a TTLCache instance.")

    def decorator(fn: Callable[..., T]) -> Callable[..., T]:
        if not callable(fn):
            raise TypeError("Decorated target must be callable.")

        @functools.wraps(fn)
        def wrapper(*args: Any, **kwargs: Any) -> T:
            key = (fn.__qualname__, make_cache_key(args, kwargs))
            result = cache.get(key, _MISSING)
            if result is not _MISSING:
                return result
            computed = fn(*args, **kwargs)
            cache.set(key, computed)
            return computed

        return wrapper

    return decorator
'''
            explanation = (
                f"Implemented `{challenge_title}` using an `OrderedDict`-backed `TTLCache` guarded "
                f"by `threading.RLock` for O(1) LRU eviction and injected monotonic clock checks. "
                f"Added `_MISSING` sentinel support so caching `None` or falsy values still registers "
                f"as a valid hit, plus `cached_execution` to wrap `{target_module}::{target_symbol}` non-invasively."
            )
            return code, explanation

        if archetype == "batch_runner":
            code = f'''"""Fault-tolerant batch execution pipeline for {target_module} ({target_symbol})."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Callable, Dict, Iterable, List, Optional


@dataclass
class BatchItemResult:
    """Outcome record for a single item processed in a batch."""

    index: int
    item: Any
    status: str  # "succeeded" | "failed" | "skipped"
    result: Any = None
    error: Optional[str] = None
    attempts: int = 0


@dataclass
class BatchSummary:
    """Aggregated summary produced by BatchRunner.run()."""

    total: int
    succeeded: int
    failed: int
    skipped: int
    results: List[BatchItemResult] = field(default_factory=list)

    @property
    def success_rate(self) -> float:
        if self.total == 0:
            return 1.0
        return self.succeeded / self.total

    def to_dict(self) -> Dict[str, Any]:
        return {{
            "total": self.total,
            "succeeded": self.succeeded,
            "failed": self.failed,
            "skipped": self.skipped,
            "success_rate": round(self.success_rate, 4),
        }}


class BatchRunner:
    """Executes a callable across an iterable of items with retries and failure isolation."""

    def __init__(
        self,
        handler: Callable[[Any], Any],
        max_retries: int = 1,
        stop_on_error: bool = False,
    ) -> None:
        if not callable(handler):
            raise TypeError("handler must be callable.")
        if isinstance(max_retries, bool) or not isinstance(max_retries, int) or max_retries < 0:
            raise ValueError("max_retries must be a non-negative integer.")
        self.handler = handler
        self.max_retries = max_retries
        self.stop_on_error = bool(stop_on_error)

    def run(self, items: Iterable[Any]) -> BatchSummary:
        """Process all items, isolating errors and respecting retry/halt settings."""
        if items is None or isinstance(items, (str, bytes, dict)):
            raise TypeError("items must be a sequence or iterable of batch records, not str/bytes/dict.")

        item_list = list(items)
        results: List[BatchItemResult] = []
        succeeded = 0
        failed = 0
        skipped = 0
        halted = False

        for idx, item in enumerate(item_list):
            if halted:
                skipped += 1
                results.append(
                    BatchItemResult(
                        index=idx,
                        item=item,
                        status="skipped",
                        error="Skipped due to earlier failure with stop_on_error=True.",
                        attempts=0,
                    )
                )
                continue

            last_err: Optional[Exception] = None
            attempts = 0
            output: Any = None
            passed = False

            for _ in range(self.max_retries + 1):
                attempts += 1
                try:
                    output = self.handler(item)
                    passed = True
                    break
                except Exception as exc:
                    last_err = exc

            if passed:
                succeeded += 1
                results.append(
                    BatchItemResult(
                        index=idx,
                        item=item,
                        status="succeeded",
                        result=output,
                        attempts=attempts,
                    )
                )
            else:
                failed += 1
                results.append(
                    BatchItemResult(
                        index=idx,
                        item=item,
                        status="failed",
                        error=f"{{type(last_err).__name__}}: {{last_err}}" if last_err else "Unknown error",
                        attempts=attempts,
                    )
                )
                if self.stop_on_error:
                    halted = True

        return BatchSummary(
            total=len(item_list),
            succeeded=succeeded,
            failed=failed,
            skipped=skipped,
            results=results,
        )


def build_batch_runner(
    handler: Callable[[Any], Any],
    max_retries: int = 1,
    stop_on_error: bool = False,
) -> BatchRunner:
    """Convenience factory to wrap {target_symbol} operations into a BatchRunner."""
    return BatchRunner(handler=handler, max_retries=max_retries, stop_on_error=stop_on_error)
'''
            explanation = (
                f"Implemented `BatchRunner`, `BatchItemResult`, and `BatchSummary` to wrap "
                f"`{target_module}::{target_symbol}` operations in a resilient batch execution "
                f"pipeline. Retries transient exceptions up to `max_retries`, preserves ordering, "
                f"explicitly marks remaining items as `skipped` under `stop_on_error=True`, and rejects "
                f"ambiguous container inputs (`str`, `bytes`, `dict`, `None`)."
            )
            return code, explanation

        if archetype == "audit_trail":
            code = f'''"""Structured audit trail and execution metrics recorder for {target_module} ({target_symbol})."""

from __future__ import annotations

import json
import time
from collections import deque
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Callable, Deque, Dict, List, Optional, TypeVar

T = TypeVar("T")
ALLOWED_STATUSES = frozenset({{"success", "error", "warning"}})


@dataclass
class AuditEvent:
    """Immutable-style record representing a single audited operation."""

    action: str
    status: str = "success"
    actor: str = "system"
    duration_ms: float = 0.0
    metadata: Dict[str, Any] = field(default_factory=dict)
    timestamp: str = field(default_factory=lambda: datetime.now(timezone.utc).isoformat())

    def to_dict(self) -> Dict[str, Any]:
        return {{
            "action": self.action,
            "status": self.status,
            "actor": self.actor,
            "duration_ms": round(self.duration_ms, 3),
            "metadata": dict(self.metadata),
            "timestamp": self.timestamp,
        }}


class AuditTrail:
    """Bounded in-memory audit log with callable instrumentation and JSON export."""

    def __init__(self, max_events: int = 1000) -> None:
        if isinstance(max_events, bool) or not isinstance(max_events, int) or max_events <= 0:
            raise ValueError("max_events must be a positive integer.")
        self.max_events = max_events
        self._events: Deque[AuditEvent] = deque(maxlen=max_events)

    def record(
        self,
        action: str,
        status: str = "success",
        actor: str = "system",
        metadata: Optional[Dict[str, Any]] = None,
        duration_ms: float = 0.0,
    ) -> AuditEvent:
        """Validate and append a structured AuditEvent."""
        if not isinstance(action, str) or not action.strip():
            raise ValueError("action must be a non-empty string.")
        if status not in ALLOWED_STATUSES:
            raise ValueError(f"status must be one of {{sorted(ALLOWED_STATUSES)}}, got '{{status}}'.")
        if not isinstance(actor, str) or not actor.strip():
            raise ValueError("actor must be a non-empty string.")
        if isinstance(duration_ms, bool) or not isinstance(duration_ms, (int, float)) or duration_ms < 0:
            raise ValueError("duration_ms must be a non-negative number.")
        if metadata is not None and not isinstance(metadata, dict):
            raise TypeError("metadata must be a dictionary or None.")

        event = AuditEvent(
            action=action.strip(),
            status=status,
            actor=actor.strip(),
            duration_ms=float(duration_ms),
            metadata=dict(metadata or {{}}),
        )
        self._events.append(event)
        return event

    def track(
        self,
        action: str,
        fn: Callable[..., T],
        *args: Any,
        actor: str = "system",
        metadata: Optional[Dict[str, Any]] = None,
        **kwargs: Any,
    ) -> T:
        """Execute `fn(*args, **kwargs)`, recording latency and outcome even on error."""
        if not callable(fn):
            raise TypeError("fn must be callable.")
        start = time.perf_counter()
        meta = dict(metadata or {{}})
        try:
            result = fn(*args, **kwargs)
            elapsed_ms = (time.perf_counter() - start) * 1000.0
            self.record(action=action, status="success", actor=actor, metadata=meta, duration_ms=elapsed_ms)
            return result
        except Exception as exc:
            elapsed_ms = (time.perf_counter() - start) * 1000.0
            meta["error_type"] = type(exc).__name__
            meta["error_message"] = str(exc)
            self.record(action=action, status="error", actor=actor, metadata=meta, duration_ms=elapsed_ms)
            raise

    def query(
        self,
        status: Optional[str] = None,
        action: Optional[str] = None,
        actor: Optional[str] = None,
    ) -> List[AuditEvent]:
        """Return events matching all supplied filter predicates."""
        if status is not None and status not in ALLOWED_STATUSES:
            raise ValueError(f"Invalid status filter: {{status}}")
        return [
            ev
            for ev in self._events
            if (status is None or ev.status == status)
            and (action is None or ev.action == action)
            and (actor is None or ev.actor == actor)
        ]

    def summary(self) -> Dict[str, Any]:
        """Return aggregate event counts by status."""
        counts = {{"success": 0, "error": 0, "warning": 0}}
        total_ms = 0.0
        for ev in self._events:
            counts[ev.status] += 1
            total_ms += ev.duration_ms
        total = len(self._events)
        return {{
            "total_events": total,
            "by_status": counts,
            "avg_duration_ms": round(total_ms / total, 3) if total else 0.0,
        }}

    def export_json(self) -> str:
        """Serialize all retained audit events as formatted JSON."""
        return json.dumps([ev.to_dict() for ev in self._events], indent=2)
'''
            explanation = (
                f"Implemented `AuditEvent` and bounded `AuditTrail` using `collections.deque(maxlen=max_events)` "
                f"to provide non-intrusive instrumentation for `{target_module}::{target_symbol}`. "
                f"The `track()` wrapper captures elapsed latency in milliseconds and logs exception metadata "
                f"before re-raising so application error semantics are preserved."
            )
            return code, explanation

        if archetype == "rate_limiter":
            code = f'''"""Sliding-window per-key rate limiter for {target_module} ({target_symbol})."""

from __future__ import annotations

import threading
import time
from collections import deque
from typing import Any, Callable, Deque, Dict, Optional, TypeVar

T = TypeVar("T")


class RateLimitExceeded(Exception):
    """Raised when a caller exceeds the configured sliding-window quota."""

    def __init__(self, key: str, retry_after: float) -> None:
        self.key = key
        self.retry_after = max(0.0, float(retry_after))
        super().__init__(
            f"Rate limit exceeded for key '{{key}}'. Retry after {{self.retry_after:.2f}}s."
        )


class SlidingWindowRateLimiter:
    """Thread-safe sliding-window rate limiter with injectable monotonic clock."""

    def __init__(
        self,
        limit: int,
        window_seconds: float,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        if isinstance(limit, bool) or not isinstance(limit, int) or limit <= 0:
            raise ValueError("limit must be a positive integer.")
        if isinstance(window_seconds, bool) or not isinstance(window_seconds, (int, float)) or window_seconds <= 0:
            raise ValueError("window_seconds must be a positive number.")
        if not callable(clock):
            raise TypeError("clock must be callable.")

        self.limit = limit
        self.window_seconds = float(window_seconds)
        self._clock = clock
        self._lock = threading.RLock()
        self._buckets: Dict[str, Deque[float]] = {{}}

    @staticmethod
    def _validate_key(key: str) -> str:
        if not isinstance(key, str) or not key.strip():
            raise ValueError("Rate limiter key must be a non-empty string.")
        return key.strip()

    def _prune(self, key: str, now: float) -> Deque[float]:
        bucket = self._buckets.setdefault(key, deque())
        cutoff = now - self.window_seconds
        while bucket and bucket[0] <= cutoff:
            bucket.popleft()
        return bucket

    def allow(self, key: str) -> bool:
        """Consume one slot if within quota and return True; otherwise return False."""
        cleaned = self._validate_key(key)
        with self._lock:
            now = self._clock()
            bucket = self._prune(cleaned, now)
            if len(bucket) >= self.limit:
                return False
            bucket.append(now)
            return True

    def check(self, key: str) -> None:
        """Enforce quota for `key`, raising RateLimitExceeded with retry_after if exhausted."""
        cleaned = self._validate_key(key)
        with self._lock:
            now = self._clock()
            bucket = self._prune(cleaned, now)
            if len(bucket) >= self.limit:
                oldest = bucket[0]
                retry_after = max(0.0, (oldest + self.window_seconds) - now)
                raise RateLimitExceeded(cleaned, retry_after)
            bucket.append(now)

    def remaining(self, key: str) -> int:
        """Return remaining slots for `key` at the current instant."""
        cleaned = self._validate_key(key)
        with self._lock:
            now = self._clock()
            bucket = self._prune(cleaned, now)
            return max(0, self.limit - len(bucket))

    def reset(self, key: Optional[str] = None) -> None:
        """Clear rate-limit history for one key or all keys."""
        with self._lock:
            if key is None:
                self._buckets.clear()
            else:
                cleaned = self._validate_key(key)
                self._buckets.pop(cleaned, None)

    def guard(self, key: str, fn: Callable[..., T], *args: Any, **kwargs: Any) -> T:
        """Protect execution of a callable such as {target_symbol} with quota enforcement."""
        if not callable(fn):
            raise TypeError("fn must be callable.")
        self.check(key)
        return fn(*args, **kwargs)
'''
            explanation = (
                f"Implemented `SlidingWindowRateLimiter` and `RateLimitExceeded` to protect "
                f"`{target_module}::{target_symbol}` invocations per tenant/client key. Uses an "
                f"exact sliding window with `deque` pruning and an injectable clock for deterministic tests."
            )
            return code, explanation

        if archetype == "query_paginator":
            code = f'''"""Filtering, sorting, and bounded pagination utilities for {target_module} ({target_symbol})."""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Any, Dict, Iterable, List, Optional, Sequence, Tuple

_MISSING = object()


@dataclass
class PageResult:
    """Paginated slice and navigation metadata."""

    items: List[Any]
    page: int
    page_size: int
    total_items: int
    total_pages: int
    has_next: bool
    has_prev: bool

    def to_dict(self) -> Dict[str, Any]:
        return {{
            "items": self.items,
            "page": self.page,
            "page_size": self.page_size,
            "total_items": self.total_items,
            "total_pages": self.total_pages,
            "has_next": self.has_next,
            "has_prev": self.has_prev,
        }}


def _extract_field(record: Any, field_name: str) -> Any:
    if isinstance(record, dict):
        return record.get(field_name, _MISSING)
    return getattr(record, field_name, _MISSING)


def filter_records(
    records: Iterable[Any], filters: Optional[Dict[str, Any]] = None
) -> List[Any]:
    """Filter dicts or objects matching all key/value pairs in `filters`."""
    if records is None:
        raise TypeError("records cannot be None.")
    items = list(records)
    if not filters:
        return items
    if not isinstance(filters, dict):
        raise TypeError("filters must be a dict or None.")

    matched: List[Any] = []
    for rec in items:
        ok = True
        for key, expected in filters.items():
            actual = _extract_field(rec, key)
            if actual is _MISSING or actual != expected:
                ok = False
                break
        if ok:
            matched.append(rec)
    return matched


def sort_records(
    records: Iterable[Any], sort_by: Optional[str] = None, descending: bool = False
) -> List[Any]:
    """Sort dicts or objects by `sort_by`, validating field existence."""
    if records is None:
        raise TypeError("records cannot be None.")
    items = list(records)
    if not sort_by or not items:
        return items
    if not isinstance(sort_by, str) or not sort_by.strip():
        raise ValueError("sort_by must be a non-empty field name.")

    field_name = sort_by.strip()
    for rec in items:
        if _extract_field(rec, field_name) is _MISSING:
            raise ValueError(f"Unknown sort field '{{field_name}}' on record.")

    def _key(rec: Any) -> Tuple[bool, Any]:
        val = _extract_field(rec, field_name)
        return (val is None, val if val is not None else "")

    return sorted(items, key=_key, reverse=bool(descending))


def paginate_items(
    records: Sequence[Any] | Iterable[Any],
    page: int = 1,
    page_size: int = 20,
    filters: Optional[Dict[str, Any]] = None,
    sort_by: Optional[str] = None,
    descending: bool = False,
) -> PageResult:
    """Filter, sort, and return a validated PageResult slice."""
    if isinstance(page, bool) or not isinstance(page, int) or page < 1:
        raise ValueError("page must be an integer >= 1.")
    if (
        isinstance(page_size, bool)
        or not isinstance(page_size, int)
        or page_size < 1
        or page_size > 200
    ):
        raise ValueError("page_size must be an integer between 1 and 200.")

    filtered = filter_records(records, filters=filters)
    ordered = sort_records(filtered, sort_by=sort_by, descending=descending)

    total_items = len(ordered)
    total_pages = math.ceil(total_items / page_size) if total_items > 0 else 0

    start = (page - 1) * page_size
    end = start + page_size
    page_items = ordered[start:end] if start < total_items else []

    has_prev = page > 1 and total_pages > 0
    has_next = page < total_pages

    return PageResult(
        items=page_items,
        page=page,
        page_size=page_size,
        total_items=total_items,
        total_pages=total_pages,
        has_next=has_next,
        has_prev=has_prev,
    )
'''
            explanation = (
                f"Implemented `PageResult`, `filter_records`, `sort_records`, and `paginate_items` "
                f"supporting both dictionary payloads and domain objects produced by `{target_module}::{target_symbol}`. "
                f"Enforces strict bounds on `page` and `page_size` and fails fast on unknown sort fields."
            )
            return code, explanation

        # input_guard
        code = f'''"""Declarative schema and boundary input validator for {target_module} ({target_symbol})."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Callable, Dict, Iterable, List, Optional, Tuple, Type, TypeVar

T = TypeVar("T")


@dataclass
class ValidationIssue:
    """Describes a single field-level validation failure."""

    field: str
    message: str


class InputValidationError(ValueError):
    """Aggregates one or more ValidationIssue entries."""

    def __init__(self, issues: List[ValidationIssue]) -> None:
        self.issues = list(issues)
        summary = "; ".join(f"{{i.field}}: {{i.message}}" for i in self.issues)
        super().__init__(f"Input validation failed ({{len(self.issues)}} issue(s)): {{summary}}")


@dataclass
class _FieldRule:
    field: str
    required: bool = True
    expected_type: Optional[Type[Any]] = None
    min_value: Optional[float] = None
    max_value: Optional[float] = None
    choices: Optional[Tuple[Any, ...]] = None
    strip_strings: bool = True
    validator: Optional[Callable[[Any], bool]] = None


class PayloadValidator:
    """Declarative payload validator with normalization and full error aggregation."""

    def __init__(self, strict: bool = False) -> None:
        self.strict = bool(strict)
        self._rules: Dict[str, _FieldRule] = {{}}

    def add_rule(
        self,
        field: str,
        required: bool = True,
        expected_type: Optional[Type[Any]] = None,
        min_value: Optional[float] = None,
        max_value: Optional[float] = None,
        choices: Optional[Iterable[Any]] = None,
        strip_strings: bool = True,
        validator: Optional[Callable[[Any], bool]] = None,
    ) -> "PayloadValidator":
        if not isinstance(field, str) or not field.strip():
            raise ValueError("field name must be a non-empty string.")
        if min_value is not None and max_value is not None and min_value > max_value:
            raise ValueError("min_value cannot exceed max_value.")
        if validator is not None and not callable(validator):
            raise TypeError("validator predicate must be callable.")

        self._rules[field] = _FieldRule(
            field=field,
            required=required,
            expected_type=expected_type,
            min_value=min_value,
            max_value=max_value,
            choices=tuple(choices) if choices is not None else None,
            strip_strings=strip_strings,
            validator=validator,
        )
        return self

    def validate(self, payload: Dict[str, Any]) -> Dict[str, Any]:
        """Validate and normalize `payload` without mutating the caller's dictionary."""
        if not isinstance(payload, dict):
            raise TypeError(f"payload must be a dict, got {{type(payload).__name__}}.")

        normalized = dict(payload)
        issues: List[ValidationIssue] = []

        if self.strict:
            for extra_key in sorted(set(normalized.keys()) - set(self._rules.keys())):
                issues.append(ValidationIssue(extra_key, "Unexpected field is not allowed in strict mode."))

        for field_name, rule in self._rules.items():
            if field_name not in normalized or normalized[field_name] is None:
                if rule.required:
                    issues.append(ValidationIssue(field_name, "Field is required."))
                continue

            value = normalized[field_name]
            if isinstance(value, str) and rule.strip_strings:
                value = value.strip()
                normalized[field_name] = value
                if rule.required and value == "":
                    issues.append(ValidationIssue(field_name, "String field cannot be blank."))
                    continue

            if rule.expected_type is not None:
                if rule.expected_type is int and isinstance(value, bool):
                    issues.append(ValidationIssue(field_name, "Expected int, got bool."))
                    continue
                if not isinstance(value, rule.expected_type):
                    issues.append(
                        ValidationIssue(
                            field_name,
                            f"Expected {{rule.expected_type.__name__}}, got {{type(value).__name__}}.",
                        )
                    )
                    continue

            if rule.min_value is not None and isinstance(value, (int, float)) and not isinstance(value, bool):
                if value < rule.min_value:
                    issues.append(ValidationIssue(field_name, f"Must be >= {{rule.min_value}}."))
            if rule.max_value is not None and isinstance(value, (int, float)) and not isinstance(value, bool):
                if value > rule.max_value:
                    issues.append(ValidationIssue(field_name, f"Must be <= {{rule.max_value}}."))

            if rule.choices is not None and value not in rule.choices:
                issues.append(ValidationIssue(field_name, f"Must be one of {{rule.choices}}."))

            if rule.validator is not None:
                try:
                    ok = bool(rule.validator(value))
                except Exception as exc:
                    issues.append(ValidationIssue(field_name, f"Custom validator raised {{exc}}."))
                else:
                    if not ok:
                        issues.append(ValidationIssue(field_name, "Failed custom validation predicate."))

        if issues:
            raise InputValidationError(issues)
        return normalized


def validate_and_call(
    validator: PayloadValidator,
    payload: Dict[str, Any],
    fn: Callable[[Dict[str, Any]], T],
) -> T:
    """Validate `payload` before delegating to a handler such as {target_symbol}."""
    if not isinstance(validator, PayloadValidator):
        raise TypeError("validator must be a PayloadValidator instance.")
    if not callable(fn):
        raise TypeError("fn must be callable.")
    clean = validator.validate(payload)
    return fn(clean)
'''
        explanation = (
            f"Implemented `PayloadValidator`, `ValidationIssue`, `InputValidationError`, and "
            f"`validate_and_call` to enforce declarative boundary validation before `{target_module}::{target_symbol}` "
            f"executes. Handles non-dict rejection, whitespace trimming, `bool`-as-`int` pitfalls, "
            f"strict extra-key checking, and multi-field error aggregation."
        )
        return code, explanation
