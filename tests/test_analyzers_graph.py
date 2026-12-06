"""Tests for multi-language analyzers and the Repository Knowledge Graph."""

from __future__ import annotations

import shutil
from pathlib import Path

from analyzers.cpp.cpp_analyzer import CppAnalyzer
from analyzers.python.python_analyzer import PythonAnalyzer
from analyzers.typescript.ts_analyzer import TypeScriptAnalyzer
from services.knowledge_graph.graph import KnowledgeGraph


def _create_polyglot_repo(root: Path) -> None:
    (root / "src").mkdir(parents=True, exist_ok=True)
    (root / "tests").mkdir(parents=True, exist_ok=True)

    (root / "src" / "engine.py").write_text(
        '''"""Core billing engine."""

class BaseProcessor:
    def validate(self, amount: int) -> bool:
        return amount > 0


class BillingEngine(BaseProcessor):
    def charge(self, amount: int) -> int:
        if not self.validate(amount):
            raise ValueError("Invalid amount")
        return compute_fee(amount) + amount


def compute_fee(amount: int) -> int:
    return max(1, amount // 10)
''',
        encoding="utf-8",
    )

    (root / "tests" / "test_engine.py").write_text(
        '''from src.engine import BillingEngine, compute_fee


def test_charge_works():
    eng = BillingEngine()
    assert eng.charge(100) == 110


def test_fee_minimum():
    assert compute_fee(5) == 1
''',
        encoding="utf-8",
    )

    (root / "src" / "widget.ts").write_text(
        '''import { formatMoney } from "./fmt";

export interface Summary {
  total: number;
}

export class WidgetStore {
  compute(val: number): string {
    return formatMoney(val);
  }
}

export function renderBadge(label: string): string {
  return `[${label}]`;
}
''',
        encoding="utf-8",
    )

    (root / "src" / "math_ops.cpp").write_text(
        '''#include <iostream>

class Accumulator {
public:
    int add(int a, int b) {
        return a + b;
    }
};

int double_val(int x) {
    return x * 2;
}
''',
        encoding="utf-8",
    )


def test_python_analyzer_extracts_symbols_and_edges(tmp_path: Path):
    _create_polyglot_repo(tmp_path)
    analyzer = PythonAnalyzer()
    res = analyzer.analyze(tmp_path)

    assert res.language == "Python"
    assert res.support_status == "full"
    class_names = {c.name for c in res.classes}
    assert "BaseProcessor" in class_names
    assert "BillingEngine" in class_names
    func_names = {f.name for f in res.functions}
    assert "compute_fee" in func_names
    assert "test_charge_works" in func_names

    edge_types = {e.edge_type for e in res.relationships}
    assert "inherits" in edge_types
    assert "calls" in edge_types
    assert "covers" in edge_types


def test_typescript_analyzer_extracts_symbols(tmp_path: Path):
    _create_polyglot_repo(tmp_path)
    analyzer = TypeScriptAnalyzer()
    res = analyzer.analyze(tmp_path)

    assert res.language == "TypeScript/JavaScript"
    assert res.support_status in ("full", "partial")
    if res.support_status == "full":
        class_names = {c.name for c in res.classes}
        func_names = {f.name for f in res.functions}
        assert "WidgetStore" in class_names
        assert "renderBadge" in func_names


def test_cpp_analyzer_handles_valid_and_broken_code(tmp_path: Path):
    _create_polyglot_repo(tmp_path)
    analyzer = CppAnalyzer()
    res = analyzer.analyze(tmp_path)

    assert res.language == "C++"
    if shutil.which("clang"):
        class_names = {c.name for c in res.classes}
        func_names = {f.name for f in res.functions}
        assert "Accumulator" in class_names
        assert "double_val" in func_names

    # Broken syntax reports partial/warnings cleanly without crashing
    (tmp_path / "src" / "broken.cpp").write_text("int broken_fn( {", encoding="utf-8")
    broken_res = analyzer.analyze(tmp_path, files=["src/broken.cpp"])
    assert broken_res.support_status in ("partial", "unavailable")


def test_knowledge_graph_queries_and_confidence(tmp_path: Path):
    _create_polyglot_repo(tmp_path)
    py_res = PythonAnalyzer().analyze(tmp_path)
    ts_res = TypeScriptAnalyzer().analyze(tmp_path)

    kg = KnowledgeGraph.from_language_results("poly-repo", [py_res, ts_res])
    assert len(kg.nodes) >= 5
    assert any(e["confidence"] == "verified" for e in kg.edges)

    callers = kg.find_callers("compute_fee")
    assert len(callers) >= 1
    assert any(c.get("confidence") in ("verified", "inferred") for c in callers)

    tests_for_fee = kg.find_tests_for_symbol("compute_fee")
    assert any("test_engine.py" in t.get("file_path", "") for t in tests_for_fee)

    hierarchy = kg.explore_class_hierarchy()
    assert any(
        h.get("base") == "BaseProcessor" and h.get("subclass") == "BillingEngine"
        for h in hierarchy
    )

    flows = kg.trace_execution_flows("charge")
    assert isinstance(flows, list)

    impact = kg.find_impacted_components("compute_fee")
    assert "src/engine.py" in impact.get("affected_files", [])

    related = kg.find_related_files("src/engine.py")
    assert isinstance(related, list)
