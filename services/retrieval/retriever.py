"""Layered repository-aware code retrieval with secret scrubbing and optional embedding cache."""

from __future__ import annotations

import hashlib
import math
import re
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional, Set, Tuple

from core.analyzer import RepositoryAnalysis
from core.config import Config, get_config, is_secret_filename, redact_secrets
from services.knowledge_graph.graph import KnowledgeGraph

TOKEN_RE = re.compile(r"[A-Za-z0-9_]+")
STOPWORDS = frozenset(
    {
        "the",
        "and",
        "for",
        "with",
        "that",
        "this",
        "what",
        "how",
        "does",
        "where",
        "which",
        "when",
        "from",
        "into",
        "about",
        "explain",
        "show",
        "tell",
        "file",
        "function",
        "class",
        "code",
        "project",
        "repo",
        "repository",
        "are",
        "can",
        "you",
    }
)


@dataclass
class RetrievalChunk:
    """Structured retrieval result returned to Tutor and UI."""

    file_path: str
    symbol_name: str
    line_start: int
    line_end: int
    relevance_score: float
    retrieval_reason: str
    relationships: List[str] = field(default_factory=list)
    snippet: str = ""

    def to_dict(self) -> Dict[str, Any]:
        return {
            "file_path": self.file_path,
            "symbol_name": self.symbol_name,
            "line_start": self.line_start,
            "line_end": self.line_end,
            "relevance_score": round(self.relevance_score, 3),
            "retrieval_reason": self.retrieval_reason,
            "relationships": self.relationships,
            "snippet": self.snippet,
        }


def _tokenize(text: str) -> List[str]:
    parts: List[str] = []
    for raw in TOKEN_RE.findall(text):
        # Split snake_case and camelCase tokens so `transition_status` matches `transition` + `status`
        camel_split = re.sub(r"([a-z])([A-Z])", r"\1 \2", raw)
        for sub in camel_split.replace("_", " ").lower().split():
            if len(sub) >= 2 and sub not in STOPWORDS:
                parts.append(sub)
        low = raw.lower()
        if len(low) >= 2 and low not in STOPWORDS and low not in parts:
            parts.append(low)
    return parts


def _cosine_similarity(vec_a: List[float], vec_b: List[float]) -> float:
    if not vec_a or not vec_b or len(vec_a) != len(vec_b):
        return 0.0
    dot = sum(a * b for a, b in zip(vec_a, vec_b))
    na = math.sqrt(sum(a * a for a in vec_a))
    nb = math.sqrt(sum(b * b for b in vec_b))
    if na == 0.0 or nb == 0.0:
        return 0.0
    return dot / (na * nb)


class CodeRetriever:
    """Multi-layer code retriever combining path, symbol, AST, graph, and keyword signals."""

    def __init__(self, config: Optional[Config] = None, db: Optional[Any] = None) -> None:
        self.config = config or get_config()
        self.db = db

    def retrieve(
        self,
        analysis: RepositoryAnalysis,
        query: str,
        focus_file: Optional[str] = None,
        max_results: int = 8,
        max_context_chars: int = 12000,
        use_semantic: bool = False,
    ) -> List[RetrievalChunk]:
        root = Path(analysis.root_path)
        kg = KnowledgeGraph.from_dict(analysis.knowledge_graph) if analysis.knowledge_graph else KnowledgeGraph(analysis.repo_id)
        q_tokens = _tokenize(query)
        q_lower = query.lower()

        candidates: List[Tuple[float, RetrievalChunk]] = []

        # Collect candidate symbol slices from language_results (multi-language) + Python modules fallback
        symbol_entries: List[Dict[str, Any]] = []
        for lang_res in analysis.language_results:
            for sym in lang_res.get("classes", []) + lang_res.get("functions", []):
                symbol_entries.append(sym)

        if not symbol_entries:
            for mod in analysis.modules:
                for cls in mod.classes:
                    symbol_entries.append(
                        {
                            "name": cls.name,
                            "qualified_name": f"{mod.path}::{cls.name}",
                            "file_path": mod.path,
                            "line_start": cls.line_start,
                            "line_end": cls.line_end,
                            "signature": f"class {cls.name}",
                            "docstring": cls.docstring or "",
                        }
                    )
                    for m in cls.methods:
                        symbol_entries.append(
                            {
                                "name": m.name,
                                "qualified_name": f"{cls.name}.{m.name}",
                                "file_path": mod.path,
                                "line_start": m.line_start,
                                "line_end": m.line_end,
                                "signature": m.name,
                                "docstring": m.docstring or "",
                            }
                        )
                for fn in mod.functions:
                    symbol_entries.append(
                        {
                            "name": fn.name,
                            "qualified_name": f"{mod.path}::{fn.name}",
                            "file_path": mod.path,
                            "line_start": fn.line_start,
                            "line_end": fn.line_end,
                            "signature": fn.name,
                            "docstring": fn.docstring or "",
                        }
                    )

        file_cache: Dict[str, List[str]] = {}

        def _read_lines(rel_path: str) -> List[str]:
            if rel_path in file_cache:
                return file_cache[rel_path]
            if is_secret_filename(Path(rel_path).name):
                file_cache[rel_path] = []
                return []
            fp = root / rel_path
            if not fp.is_file():
                file_cache[rel_path] = []
                return []
            try:
                raw = redact_secrets(fp.read_text(encoding="utf-8", errors="replace"))
                lines = raw.splitlines()
            except OSError:
                lines = []
            file_cache[rel_path] = lines
            return lines

        seen_spans: Set[Tuple[str, int, int]] = set()
        related_to_focus: Set[str] = set()
        if focus_file:
            related_to_focus = {r["file"] for r in kg.find_related_files(focus_file)}

        # Layer 1-5 scoring on symbols
        for sym in symbol_entries:
            fpath = sym.get("file_path", "")
            if not fpath or is_secret_filename(Path(fpath).name):
                continue
            ls = max(1, int(sym.get("line_start") or 1))
            le = max(ls, int(sym.get("line_end") or ls))
            span = (fpath, ls, le)
            if span in seen_spans:
                continue

            name = sym.get("name", "")
            qual = sym.get("qualified_name", name)
            doc = sym.get("docstring") or ""
            sig = sym.get("signature") or ""

            score = 0.0
            reasons: List[str] = []

            # Layer 1: File path match + focus bias
            if focus_file and fpath == focus_file:
                score += 4.0
                reasons.append("active file")
            elif fpath in related_to_focus:
                score += 1.5
                reasons.append("graph neighbor of active file")
            if any(tok in fpath.lower() for tok in q_tokens):
                score += 2.5
                reasons.append("path match")

            # Layer 2: Symbol match
            if name.lower() in q_lower and len(name) >= 3:
                score += 6.0
                reasons.append("exact symbol match")
            elif any(tok in name.lower() for tok in q_tokens):
                score += 3.0
                reasons.append("symbol token match")

            # Layer 3: AST metadata & docstring match
            meta_tokens = set(_tokenize(f"{sig} {doc} {qual}"))
            overlap = len(set(q_tokens) & meta_tokens)
            if overlap:
                score += overlap * 1.4
                reasons.append("AST/docstring match")

            # Layer 4: Graph relationships
            rels: List[str] = []
            callers = kg.find_callers(name)
            if callers:
                score += min(2.0, 0.5 * len(callers))
                rels.append(f"{len(callers)} caller(s)")
            tests = kg.find_tests_for_symbol(name)
            if tests:
                rels.append(f"{len(tests)} test(s)")

            # Layer 5: Keyword overlap in source lines
            lines = _read_lines(fpath)
            snippet_lines = lines[ls - 1 : min(len(lines), le, ls + 65)]
            snippet_text = "\n".join(snippet_lines)
            if q_tokens and snippet_text:
                snip_counts = Counter(_tokenize(snippet_text))
                kw_hits = sum(min(3, snip_counts[t]) for t in q_tokens)
                if kw_hits:
                    score += kw_hits * 0.9
                    reasons.append("keyword match")

            if score <= 0.0 and not focus_file:
                continue

            seen_spans.add(span)
            candidates.append(
                (
                    score,
                    RetrievalChunk(
                        file_path=fpath,
                        symbol_name=qual,
                        line_start=ls,
                        line_end=min(len(lines), le) if lines else le,
                        relevance_score=score,
                        retrieval_reason=", ".join(dict.fromkeys(reasons)) or "repository context",
                        relationships=rels,
                        snippet=snippet_text[:1800],
                    ),
                )
            )

        # File-level fallback chunks for important files / non-symbol files (e.g. README, configs, routes)
        candidate_files = list(dict.fromkeys(([focus_file] if focus_file else []) + analysis.important_files + analysis.test_files[:3]))
        for fpath in candidate_files:
            if not fpath or is_secret_filename(Path(fpath).name):
                continue
            lines = _read_lines(fpath)
            if not lines:
                continue
            head_text = "\n".join(lines[:60])
            score = 1.0
            reasons = ["important repository file"]
            if focus_file and fpath == focus_file:
                score += 3.5
                reasons = ["active file overview"]
            if any(tok in fpath.lower() for tok in q_tokens):
                score += 2.5
                reasons.append("path match")
            kw_hits = sum(1 for tok in q_tokens if tok in head_text.lower())
            if kw_hits:
                score += kw_hits * 0.8
                reasons.append("content keyword match")

            deps_info = kg.find_module_dependencies(fpath)
            rels = []
            if deps_info["depends_on"]:
                rels.append(f"imports {len(deps_info['depends_on'])} module(s)")
            if deps_info["used_by"]:
                rels.append(f"used by {len(deps_info['used_by'])} file(s)")

            candidates.append(
                (
                    score,
                    RetrievalChunk(
                        file_path=fpath,
                        symbol_name=Path(fpath).name,
                        line_start=1,
                        line_end=min(60, len(lines)),
                        relevance_score=score,
                        retrieval_reason=", ".join(dict.fromkeys(reasons)),
                        relationships=rels,
                        snippet=head_text[:1800],
                    ),
                )
            )

        # Optional Layer 6: Cached OpenAI embeddings (only when configured & explicitly requested)
        if use_semantic and self.config.has_openai_key and candidates:
            self._boost_with_embeddings(analysis.repo_id, query, candidates)

        candidates.sort(key=lambda item: item[0], reverse=True)

        selected: List[RetrievalChunk] = []
        used_chars = 0
        for _, chunk in candidates:
            if len(selected) >= max_results:
                break
            chunk_len = len(chunk.snippet)
            if used_chars + chunk_len > max_context_chars and selected:
                continue
            selected.append(chunk)
            used_chars += chunk_len

        return selected

    def _boost_with_embeddings(
        self,
        repo_id: str,
        query: str,
        candidates: List[Tuple[float, RetrievalChunk]],
    ) -> None:
        try:
            from openai import OpenAI

            client = OpenAI(api_key=self.config.openai_api_key, base_url=self.config.openai_base_url)
            q_emb = client.embeddings.create(model="text-embedding-3-small", input=query[:2000]).data[0].embedding

            top_slice = candidates[:10]
            for idx, (base_score, chunk) in enumerate(top_slice):
                content_hash = hashlib.sha256(chunk.snippet.encode("utf-8")).hexdigest()
                cached_vec = (
                    self.db.get_cached_embedding(repo_id, chunk.file_path, chunk.symbol_name, content_hash)
                    if self.db
                    else None
                )
                if cached_vec is None:
                    resp = client.embeddings.create(
                        model="text-embedding-3-small",
                        input=f"{chunk.file_path} {chunk.symbol_name}\n{chunk.snippet[:2000]}",
                    )
                    cached_vec = resp.data[0].embedding
                    if self.db:
                        self.db.save_cached_embedding(
                            repo_id, chunk.file_path, chunk.symbol_name, content_hash, cached_vec
                        )
                sim = _cosine_similarity(q_emb, cached_vec)
                if sim > 0:
                    chunk.relevance_score = base_score + sim * 5.0
                    chunk.retrieval_reason = f"{chunk.retrieval_reason}, semantic ({sim:.2f})"
                    candidates[idx] = (chunk.relevance_score, chunk)
        except Exception:
            # Semantic layer is strictly optional and never breaks keyword/AST/graph retrieval
            return
