"""Guided 'Teach Me This Repository' 10-stage learning path builder."""

from __future__ import annotations

from typing import Any, Dict, List

from core.analyzer import RepositoryAnalysis
from services.knowledge_graph.graph import KnowledgeGraph


def build_learning_path(
    analysis: RepositoryAnalysis, completed_stages: List[int] | None = None
) -> Dict[str, Any]:
    """Generate an adaptive 10-stage guided onboarding curriculum from actual repo metadata."""
    done_set = set(completed_stages or [])
    kg = (
        KnowledgeGraph.from_dict(analysis.knowledge_graph)
        if analysis.knowledge_graph
        else KnowledgeGraph(analysis.repo_id)
    )

    non_test = analysis.non_test_modules()
    important = analysis.important_files[:5]
    top_classes = [
        f"{m.path}::{c.name}"
        for m in non_test
        for c in m.classes
    ][:6]
    top_functions = [
        f"{m.path}::{f.name}"
        for m in non_test
        for f in m.functions
        if not f.name.startswith("_")
    ][:8]

    sample_entry = (
        non_test[0].functions[0].name
        if non_test and non_test[0].functions
        else (non_test[0].classes[0].name if non_test and non_test[0].classes else "")
    )
    flows = kg.trace_execution_flows(sample_entry) if sample_entry else []
    hierarchies = kg.explore_class_hierarchy()

    stages: List[Dict[str, Any]] = [
        {
            "stage": 1,
            "title": "Project Overview",
            "explanation": (
                f"`{analysis.repo_name}` is a {analysis.primary_language} project comprising "
                f"{analysis.total_files} files and {analysis.total_lines} lines of code. "
                + (
                    f"Primary capabilities observed: {analysis.existing_features[0]}"
                    if analysis.existing_features
                    else "Explore its modules below to inspect functionality."
                )
            ),
            "relevant_files": important[:3],
            "important_symbols": top_classes[:3] + top_functions[:3],
            "example_questions": ["What does this project do?"],
            "knowledge_check": {
                "question": f"What is the primary programming language detected in `{analysis.repo_name}`?",
                "options": list(dict.fromkeys([analysis.primary_language, "Go", "Rust", "Ruby"])),
                "answer": analysis.primary_language,
            },
        },
        {
            "stage": 2,
            "title": "Technology Stack",
            "explanation": (
                f"Detected frameworks/tooling: {', '.join(analysis.frameworks) or 'Standard Library'}. "
                f"Declared dependencies ({len(analysis.dependencies)}): {', '.join(analysis.dependencies[:10]) or 'None declared'}."
            ),
            "relevant_files": [f for f in ("requirements.txt", "pyproject.toml", "package.json") if f in important or f in analysis.important_files],
            "important_symbols": analysis.frameworks,
            "example_questions": ["Which external dependencies does this codebase rely on?"],
            "knowledge_check": {
                "question": "How many external dependencies were detected in project manifests?",
                "options": [
                    str(len(analysis.dependencies)),
                    str(len(analysis.dependencies) + 7),
                    "100+",
                ],
                "answer": str(len(analysis.dependencies)),
            },
        },
        {
            "stage": 3,
            "title": "Directory Structure",
            "explanation": (
                f"The repository layout spans {analysis.total_files} non-ignored source/config files. "
                f"Key entry and core files ranked by symbol density: {', '.join(important) or 'N/A'}."
            ),
            "relevant_files": important,
            "important_symbols": [],
            "example_questions": ["Which modules are most important?"],
            "knowledge_check": {
                "question": "Which of these is one of the highest-ranked files in this repository?",
                "options": list(dict.fromkeys(([important[0]] if important else ["N/A"]) + ["random_unused.tmp", "missing.xyz"])),
                "answer": important[0] if important else "N/A",
            },
        },
        {
            "stage": 4,
            "title": "Core Architecture",
            "explanation": (
                f"Knowledge Graph extracted {len(kg.nodes)} symbol/file nodes and {len(kg.edges)} "
                f"structural or call relationships across {', '.join(analysis.languages.keys())}."
            ),
            "relevant_files": important[:4],
            "important_symbols": top_classes[:4],
            "example_questions": ["Explain the complete architecture."],
            "knowledge_check": {
                "question": "What does the Knowledge Graph distinguish on every dependency edge?",
                "options": [
                    "Verified static edges vs inferred call edges",
                    "Random guesses",
                    "Runtime memory leaks only",
                ],
                "answer": "Verified static edges vs inferred call edges",
            },
        },
        {
            "stage": 5,
            "title": "Important Modules",
            "explanation": (
                "Focus first on high-density source modules before editing: "
                + (", ".join(f"`{m.path}` ({m.lines}L)" for m in non_test[:5]) or "No source modules parsed.")
            ),
            "relevant_files": [m.path for m in non_test[:5]],
            "important_symbols": top_classes[:5] + top_functions[:5],
            "example_questions": [
                f"Explain `{non_test[0].path}`" if non_test else "Explain the main module"
            ],
            "knowledge_check": {
                "question": f"How many non-test Python modules were parsed in `{analysis.repo_name}`?",
                "options": [str(len(non_test)), str(len(non_test) + 5), "0"],
                "answer": str(len(non_test)),
            },
        },
        {
            "stage": 6,
            "title": "Function & Class Relationships",
            "explanation": (
                f"Class hierarchies detected: {len(hierarchies)}. "
                + (
                    f"Example inheritance: `{hierarchies[0]['subclass']}` extends `{hierarchies[0]['base']}`."
                    if hierarchies
                    else "Modules communicate primarily through function calls and module imports."
                )
            ),
            "relevant_files": [h["file_path"] for h in hierarchies[:3]] or important[:2],
            "important_symbols": top_functions[:6],
            "example_questions": [
                f"What calls `{sample_entry}`?" if sample_entry else "Which files are connected?"
            ],
            "knowledge_check": {
                "question": "Why inspect callers and module importers before refactoring a function?",
                "options": [
                    "To identify downstream call sites and tests that could break",
                    "To increase file size",
                    "To skip writing tests",
                ],
                "answer": "To identify downstream call sites and tests that could break",
            },
        },
        {
            "stage": 7,
            "title": "Execution Flows",
            "explanation": (
                (
                    "Observed static call chain: "
                    + " -> ".join(step["symbol"] for step in flows[0])
                )
                if flows
                else "Trace entrypoints in important modules to follow how inputs flow into domain operations."
            ),
            "relevant_files": important[:3],
            "important_symbols": [step["symbol"] for step in flows[0]] if flows else top_functions[:4],
            "example_questions": ["What happens when a user invokes the primary entrypoint?"],
            "knowledge_check": {
                "question": "How are multi-step execution flows derived here?",
                "options": [
                    "By traversing static call edges in the Knowledge Graph",
                    "By guessing from README titles",
                    "By running unverified shell scripts",
                ],
                "answer": "By traversing static call edges in the Knowledge Graph",
            },
        },
        {
            "stage": 8,
            "title": "Existing Tests",
            "explanation": (
                f"Detected {len(analysis.test_files)} test file(s): {', '.join(analysis.test_files[:6]) or 'None detected'}."
            ),
            "relevant_files": analysis.test_files[:6],
            "important_symbols": [],
            "example_questions": ["Which tests cover this functionality?"],
            "knowledge_check": {
                "question": f"How many test files were discovered in `{analysis.repo_name}`?",
                "options": [str(len(analysis.test_files)), str(len(analysis.test_files) + 4)],
                "answer": str(len(analysis.test_files)),
            },
        },
        {
            "stage": 9,
            "title": "Extension Opportunities",
            "explanation": (
                f"Detected {len(analysis.feature_opportunities)} extension area(s), starting with: "
                + (analysis.feature_opportunities[0]["description"] if analysis.feature_opportunities else "Ready for feature tasks.")
            ),
            "relevant_files": [o["target"].split("::")[0] for o in analysis.feature_opportunities[:4]],
            "important_symbols": [o["target"] for o in analysis.feature_opportunities[:4]],
            "example_questions": ["What should I understand before modifying this component?"],
            "knowledge_check": {
                "question": "What should new feature tasks always preserve?",
                "options": [
                    "Existing public contracts and regression test behavior",
                    "Duplicate test assertions",
                    "Hardcoded API keys",
                ],
                "answer": "Existing public contracts and regression test behavior",
            },
        },
        {
            "stage": 10,
            "title": "Readiness for Coding Challenges",
            "explanation": (
                f"You are ready to enter Challenge Studio for `{analysis.repo_name}`, generate verified feature tasks, "
                "inspect reference solutions, and run isolated validation + mutation testing."
            ),
            "relevant_files": important[:2],
            "important_symbols": top_classes[:2] + top_functions[:2],
            "example_questions": ["What could be affected if I modify the primary module?"],
            "knowledge_check": {
                "question": "Which step verifies that generated tests genuinely detect broken code?",
                "options": ["Mutation testing & isolated sandbox validation", "Skipping tests"],
                "answer": "Mutation testing & isolated sandbox validation",
            },
        },
    ]

    for st_obj in stages:
        st_obj["completed"] = st_obj["stage"] in done_set

    return {
        "repo_id": analysis.repo_id,
        "repo_name": analysis.repo_name,
        "total_stages": len(stages),
        "completed_count": sum(1 for s in stages if s["completed"]),
        "stages": stages,
    }
