"""Grounded AI Repository Tutor backed by CodeRetriever and KnowledgeGraph."""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

from core.analyzer import RepositoryAnalysis
from core.config import Config, get_config, get_logger
from services.knowledge_graph.graph import KnowledgeGraph
from services.retrieval.retriever import CodeRetriever, RetrievalChunk

logger = get_logger(__name__)

SUGGESTED_QUESTIONS: List[str] = [
    "What does this project do?",
    "Explain the complete architecture.",
    "Which modules are most important?",
    "What should I understand before modifying this component?",
    "Which tests cover this functionality?",
    "What could be affected if I modify the primary module?",
]


@dataclass
class TutorResponse:
    """Grounded answer produced by the Repository Tutor."""

    question: str
    answer_markdown: str
    verified_facts: List[str] = field(default_factory=list)
    inferences: List[str] = field(default_factory=list)
    citations: List[Dict[str, Any]] = field(default_factory=list)
    follow_up_questions: List[str] = field(default_factory=list)
    retrieved_chunks: List[Dict[str, Any]] = field(default_factory=list)
    mode: str = "deterministic_grounded"
    created_at: str = field(default_factory=lambda: datetime.now(timezone.utc).isoformat())

    def to_dict(self) -> Dict[str, Any]:
        return {
            "question": self.question,
            "answer_markdown": self.answer_markdown,
            "verified_facts": self.verified_facts,
            "inferences": self.inferences,
            "citations": self.citations,
            "follow_up_questions": self.follow_up_questions,
            "retrieved_chunks": self.retrieved_chunks,
            "mode": self.mode,
            "created_at": self.created_at,
        }


class RepositoryTutor:
    """Explains repository architecture, symbols, flows, and impact using verified source context."""

    def __init__(self, config: Optional[Config] = None, db: Optional[Any] = None) -> None:
        self.config = config or get_config()
        self.db = db
        self.retriever = CodeRetriever(config=self.config, db=self.db)

    def answer(
        self,
        analysis: RepositoryAnalysis,
        question: str,
        focus_file: Optional[str] = None,
        history: Optional[List[Dict[str, str]]] = None,
        mode: str = "auto",
    ) -> TutorResponse:
        cleaned_q = (question or "").strip()
        if not cleaned_q:
            raise ValueError("Question cannot be empty.")

        kg = (
            KnowledgeGraph.from_dict(analysis.knowledge_graph)
            if analysis.knowledge_graph
            else KnowledgeGraph(analysis.repo_id)
        )
        chunks = self.retriever.retrieve(
            analysis=analysis,
            query=cleaned_q,
            focus_file=focus_file,
            max_results=6,
            max_context_chars=11000,
            use_semantic=(mode != "fallback" and self.config.has_openai_key),
        )

        # Build graph evidence for symbols mentioned in the question or focus file
        graph_evidence = self._collect_graph_evidence(analysis, kg, cleaned_q, focus_file, chunks)

        use_llm = (mode == "llm" or (mode == "auto" and self.config.has_openai_key))
        if use_llm and self.config.has_openai_key:
            try:
                return self._answer_with_llm(
                    analysis, cleaned_q, chunks, graph_evidence, focus_file, history or []
                )
            except Exception as exc:
                logger.warning("Tutor LLM request failed, falling back to deterministic synthesis: %s", exc)

        return self._answer_deterministic(analysis, kg, cleaned_q, chunks, graph_evidence, focus_file)

    @staticmethod
    def _collect_graph_evidence(
        analysis: RepositoryAnalysis,
        kg: KnowledgeGraph,
        question: str,
        focus_file: Optional[str],
        chunks: List[RetrievalChunk],
    ) -> Dict[str, Any]:
        target_file = focus_file or (chunks[0].file_path if chunks else (analysis.important_files[0] if analysis.important_files else ""))
        related_files = kg.find_related_files(target_file) if target_file else []
        deps = kg.find_module_dependencies(target_file) if target_file else {"depends_on": [], "used_by": []}

        # Identify symbol mentioned in question or first symbol chunk
        target_sym = ""
        q_lower = question.lower()
        for mod in analysis.modules:
            for cls in mod.classes:
                if cls.name.lower() in q_lower:
                    target_sym = cls.name
                    break
            for fn in mod.functions:
                if fn.name.lower() in q_lower:
                    target_sym = fn.name
                    break
        if not target_sym and chunks:
            target_sym = chunks[0].symbol_name.split("::")[-1]

        impact = kg.find_impacted_components(target_sym) if target_sym else {}
        flows = kg.trace_execution_flows(target_sym, max_depth=4) if target_sym else []
        return {
            "target_file": target_file,
            "target_symbol": target_sym,
            "related_files": related_files[:8],
            "dependencies": deps,
            "impact": impact,
            "flows": flows[:4],
        }

    def _answer_with_llm(
        self,
        analysis: RepositoryAnalysis,
        question: str,
        chunks: List[RetrievalChunk],
        graph_evidence: Dict[str, Any],
        focus_file: Optional[str],
        history: List[Dict[str, str]],
    ) -> TutorResponse:
        from openai import OpenAI

        client = OpenAI(api_key=self.config.openai_api_key, base_url=self.config.openai_base_url)

        context_blocks = [
            f"Repository: {analysis.repo_name} ({analysis.primary_language}, {analysis.total_files} files)",
            f"Frameworks: {', '.join(analysis.frameworks) or 'Standard Library'}",
            f"Focus File: {focus_file or 'None'}",
            f"Knowledge Graph Evidence:\n{json.dumps(graph_evidence, indent=2)[:3500]}",
            "Retrieved Source Snippets:",
        ]
        for ch in chunks:
            context_blocks.append(
                f"--- {ch.file_path} (lines {ch.line_start}-{ch.line_end}, symbol={ch.symbol_name}, reason={ch.retrieval_reason}) ---\n{ch.snippet}"
            )

        sys_prompt = (
            "You are CodeForge Repository Tutor. Answer strictly using the provided repository "
            "analysis, knowledge graph facts, and retrieved code snippets. "
            "RULES: (1) Cite exact file paths and line numbers like `file.py:12-30`. "
            "(2) Separate Verified Facts from Inferences. "
            "(3) Never invent files, functions, or runtime execution results. "
            "(4) If evidence is missing, say so plainly. Return strict JSON."
        )
        user_prompt = f"""History: {json.dumps(history[-4:])}

Question: {question}

Repository Context:
{chr(10).join(context_blocks)}

Return JSON with:
- "answer_markdown": thorough markdown explanation referencing actual files and line numbers
- "verified_facts": list of strings directly observed in files/graph
- "inferences": list of strings clearly labeled as architectural inferences
- "follow_up_questions": list of 3 tailored follow-up questions
"""
        resp = client.chat.completions.create(
            model=self.config.openai_model,
            messages=[
                {"role": "system", "content": sys_prompt},
                {"role": "user", "content": user_prompt},
            ],
            temperature=0.2,
            response_format={"type": "json_object"},
        )
        raw = resp.choices[0].message.content or "{}"
        parsed = json.loads(raw)

        citations = [
            {
                "file_path": ch.file_path,
                "symbol_name": ch.symbol_name,
                "line_start": ch.line_start,
                "line_end": ch.line_end,
            }
            for ch in chunks
        ]
        return TutorResponse(
            question=question,
            answer_markdown=str(parsed.get("answer_markdown", "")).strip() or "No answer generated.",
            verified_facts=[str(x) for x in parsed.get("verified_facts", [])],
            inferences=[str(x) for x in parsed.get("inferences", [])],
            citations=citations,
            follow_up_questions=[str(x) for x in parsed.get("follow_up_questions", SUGGESTED_QUESTIONS[:3])],
            retrieved_chunks=[ch.to_dict() for ch in chunks],
            mode="openai_grounded",
        )

    @staticmethod
    def _answer_deterministic(
        analysis: RepositoryAnalysis,
        kg: KnowledgeGraph,
        question: str,
        chunks: List[RetrievalChunk],
        graph_evidence: Dict[str, Any],
        focus_file: Optional[str],
    ) -> TutorResponse:
        q_lower = question.lower()
        verified: List[str] = []
        inferences: List[str] = []
        lines: List[str] = []

        target_file = graph_evidence.get("target_file") or ""
        target_sym = graph_evidence.get("target_symbol") or ""

        verified.append(
            f"Repository `{analysis.repo_name}` contains {analysis.total_files} files ({analysis.total_lines} lines); primary language is {analysis.primary_language}."
        )
        if analysis.frameworks:
            verified.append(f"Detected frameworks/tooling: {', '.join(analysis.frameworks)}.")

        if "architecture" in q_lower or "what does this project do" in q_lower or "important" in q_lower:
            lines.append(f"### Repository Overview: `{analysis.repo_name}`")
            lines.append(
                f"Primary language: **{analysis.primary_language}** across **{analysis.total_files}** files "
                f"({len(analysis.modules)} Python modules, {len(analysis.test_files)} test file(s))."
            )
            if analysis.existing_features:
                lines.append("\n**Verified Core Capabilities:**")
                for feat in analysis.existing_features[:8]:
                    lines.append(f"- {feat}")
            if analysis.important_files:
                lines.append("\n**Key Modules:**")
                for imp in analysis.important_files[:6]:
                    lines.append(f"- `{imp}`")
            inferences.append(
                "Module importance is inferred from AST symbol density, line count, and entrypoint naming."
            )
        elif "affected" in q_lower or "call" in q_lower or "impact" in q_lower or "before modifying" in q_lower:
            impact = graph_evidence.get("impact", {})
            lines.append(f"### Impact & Call Graph Analysis for `{target_sym or target_file}`")
            callers = impact.get("direct_callers", [])
            if callers:
                lines.append("\n**Direct Callers / References:**")
                for c in callers[:8]:
                    lines.append(
                        f"- `{c['caller_name']}` at `{c['file_path']}:{c['line']}` ({c['edge_type']}, {c['confidence']})"
                    )
                    verified.append(f"`{c['file_path']}:{c['line']}` references `{target_sym}`.")
            else:
                lines.append(
                    f"\nNo direct static callers were resolved for `{target_sym or target_file}` inside the Knowledge Graph."
                )
            affected = impact.get("affected_files", [])
            if affected:
                lines.append("\n**Potentially Affected Files:**")
                for af in affected[:8]:
                    lines.append(f"- `{af}`")
            tests = impact.get("associated_tests", [])
            if tests:
                lines.append("\n**Associated Tests:**")
                for t in tests[:6]:
                    lines.append(f"- `{t['file_path']}:{t['line']}` (`{t['test_name']}`)")
            inferences.append(
                "Dynamic dispatch, reflection, or cross-service HTTP calls cannot be exhaustively guaranteed by static AST analysis alone."
            )
        elif "test" in q_lower:
            lines.append(f"### Test Coverage Inspection for `{analysis.repo_name}`")
            if analysis.test_files:
                lines.append("\n**Detected Test Files:**")
                for tf in analysis.test_files[:10]:
                    lines.append(f"- `{tf}`")
                    verified.append(f"Test file present: `{tf}`.")
            else:
                lines.append("No dedicated test files were detected in this repository snapshot.")
            tests = graph_evidence.get("impact", {}).get("associated_tests", [])
            if tests:
                lines.append(f"\n**Tests referencing `{target_sym}`:**")
                for t in tests:
                    lines.append(f"- `{t['file_path']}:{t['line']}` -> `{t['test_name']}`")
        else:
            lines.append(f"### Grounded Code Inspection (`{target_file or analysis.repo_name}`)")
            deps = graph_evidence.get("dependencies", {})
            if deps.get("depends_on"):
                lines.append("\n**Module Imports / Dependencies:**")
                for d in deps["depends_on"][:8]:
                    lines.append(f"- `{d['target']}` ({d['edge_type']}, {d['confidence']})")
            flows = graph_evidence.get("flows", [])
            if flows:
                lines.append("\n**Likely Call Flows:**")
                for fl in flows:
                    lines.append(" -> ".join(f"`{step['symbol']}`" for step in fl))

        if chunks:
            lines.append("\n**Relevant Source Locations:**")
            for ch in chunks[:4]:
                lines.append(
                    f"- `{ch.file_path}:{ch.line_start}-{ch.line_end}` (`{ch.symbol_name}`) — {ch.retrieval_reason}"
                )
                verified.append(f"Inspected `{ch.file_path}` lines {ch.line_start}-{ch.line_end}.")
        else:
            lines.append(
                "\nNo matching source snippets were found for your query in the analyzed files."
            )

        lines.append(
            "\n> *Generated in deterministic grounded mode (no external LLM call). Static facts are drawn from AST & Knowledge Graph metadata without executing repository code.*"
        )

        citations = [
            {
                "file_path": ch.file_path,
                "symbol_name": ch.symbol_name,
                "line_start": ch.line_start,
                "line_end": ch.line_end,
            }
            for ch in chunks
        ]
        follow_ups = [
            f"What calls `{target_sym}`?" if target_sym else "Which modules are most important?",
            f"Which tests cover `{target_file}`?" if target_file else "Which tests cover this functionality?",
            f"What could be affected if I modify `{target_file}`?" if target_file else "Explain the complete architecture.",
        ]
        return TutorResponse(
            question=question,
            answer_markdown="\n".join(lines),
            verified_facts=list(dict.fromkeys(verified)),
            inferences=inferences,
            citations=citations,
            follow_up_questions=follow_ups,
            retrieved_chunks=[ch.to_dict() for ch in chunks],
            mode="deterministic_grounded",
        )
