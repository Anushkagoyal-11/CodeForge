"""Python AST analyzer extracting symbols, complexity, calls, inheritance, and test edges."""

from __future__ import annotations

import ast
import os
from pathlib import Path
from typing import Dict, List, Optional, Set

from analyzers.base import BaseAnalyzer, LanguageAnalysisResult, RelationshipEdge, SymbolNode
from core.config import IGNORED_DIRS


def _unparse(node: Optional[ast.AST]) -> Optional[str]:
    if node is None:
        return None
    try:
        return ast.unparse(node)
    except Exception:
        return None


def _complexity(node: ast.AST) -> int:
    score = 1
    for child in ast.walk(node):
        if isinstance(
            child,
            (
                ast.If,
                ast.For,
                ast.AsyncFor,
                ast.While,
                ast.Try,
                ast.With,
                ast.AsyncWith,
                ast.ExceptHandler,
            ),
        ):
            score += 1
        elif isinstance(child, ast.BoolOp):
            score += max(0, len(child.values) - 1)
    return score


def _is_test_path(rel_path: str) -> bool:
    p = Path(rel_path)
    lower = p.name.lower()
    parts = [part.lower() for part in p.parts]
    return (
        lower.startswith("test_")
        or lower.endswith("_test.py")
        or lower == "conftest.py"
        or "tests" in parts
        or "test" in parts
    )


def _extract_calls(func_node: ast.AST) -> List[tuple[str, int]]:
    calls: List[tuple[str, int]] = []
    for child in ast.walk(func_node):
        if isinstance(child, ast.Call):
            callee = ""
            if isinstance(child.func, ast.Name):
                callee = child.func.id
            elif isinstance(child.func, ast.Attribute):
                callee = child.func.attr
            if callee:
                calls.append((callee, getattr(child, "lineno", 0)))
    return calls


def _format_signature(node: ast.FunctionDef | ast.AsyncFunctionDef) -> str:
    params: List[str] = []
    for arg in node.args.posonlyargs + node.args.args:
        if arg.arg in {"self", "cls"}:
            continue
        ann = _unparse(arg.annotation)
        params.append(f"{arg.arg}: {ann}" if ann else arg.arg)
    for arg in node.args.kwonlyargs:
        ann = _unparse(arg.annotation)
        params.append(f"{arg.arg}: {ann}" if ann else arg.arg)
    if node.args.vararg:
        params.append(f"*{node.args.vararg.arg}")
    if node.args.kwarg:
        params.append(f"**{node.args.kwarg.arg}")
    ret = _unparse(node.returns)
    prefix = "async def" if isinstance(node, ast.AsyncFunctionDef) else "def"
    return f"{prefix} {node.name}({', '.join(params)})" + (f" -> {ret}" if ret else "")


class PythonAnalyzer(BaseAnalyzer):
    """Deep AST analyzer for Python repositories."""

    language = "Python"

    def analyze(
        self, repository_path: Path, files: Optional[List[str]] = None
    ) -> LanguageAnalysisResult:
        root = Path(repository_path).resolve()
        py_files = self._collect_py_files(root, files)

        result = LanguageAnalysisResult(
            language="Python",
            support_status="full",
            parser_backend="python.ast",
            files=py_files,
        )

        deps: Set[str] = set()
        for rel_path in py_files:
            full = root / rel_path
            if not full.is_file():
                continue
            try:
                source = full.read_text(encoding="utf-8", errors="replace")
                tree = ast.parse(source, filename=rel_path)
            except SyntaxError as exc:
                result.warnings.append(f"SyntaxError in {rel_path}:{exc.lineno}: {exc.msg}")
                continue
            except OSError as exc:
                result.warnings.append(f"Could not read {rel_path}: {exc}")
                continue

            is_test = _is_test_path(rel_path)
            mod_id = f"file:{rel_path}"
            result.modules.append(
                SymbolNode(
                    id=mod_id,
                    kind="test" if is_test else "module",
                    name=Path(rel_path).stem,
                    qualified_name=rel_path,
                    file_path=rel_path,
                    language="Python",
                    line_start=1,
                    line_end=max(1, len(source.splitlines())),
                    docstring=ast.get_docstring(tree),
                )
            )

            for node in tree.body:
                if isinstance(node, ast.Import):
                    for alias in node.names:
                        top = alias.name.split(".")[0]
                        deps.add(top)
                        result.imports.append(
                            {
                                "file": rel_path,
                                "module": alias.name,
                                "symbols": [],
                                "line": getattr(node, "lineno", 0),
                            }
                        )
                        result.relationships.append(
                            RelationshipEdge(
                                source=mod_id,
                                target=f"module:{alias.name}",
                                edge_type="imports",
                                confidence="verified",
                                file_path=rel_path,
                                line=getattr(node, "lineno", 0),
                            )
                        )
                elif isinstance(node, ast.ImportFrom):
                    mod_target = node.module or ""
                    if mod_target:
                        deps.add(mod_target.split(".")[0])
                    imported_names = [a.name for a in node.names]
                    result.imports.append(
                        {
                            "file": rel_path,
                            "module": mod_target,
                            "symbols": imported_names,
                            "line": getattr(node, "lineno", 0),
                        }
                    )
                    if mod_target:
                        result.relationships.append(
                            RelationshipEdge(
                                source=mod_id,
                                target=f"module:{mod_target}",
                                edge_type="imports",
                                confidence="verified",
                                file_path=rel_path,
                                line=getattr(node, "lineno", 0),
                            )
                        )
                elif isinstance(node, ast.ClassDef):
                    cls_id = f"symbol:{rel_path}::{node.name}"
                    decs = [d for d in (_unparse(dec) for dec in node.decorator_list) if d]
                    cls_node = SymbolNode(
                        id=cls_id,
                        kind="class",
                        name=node.name,
                        qualified_name=f"{rel_path}::{node.name}",
                        file_path=rel_path,
                        language="Python",
                        line_start=getattr(node, "lineno", 0),
                        line_end=getattr(node, "end_lineno", 0) or getattr(node, "lineno", 0),
                        signature=f"class {node.name}",
                        docstring=ast.get_docstring(node),
                        decorators=decs,
                        parent=mod_id,
                    )
                    result.classes.append(cls_node)
                    result.relationships.append(
                        RelationshipEdge(
                            source=mod_id,
                            target=cls_id,
                            edge_type="contains",
                            confidence="verified",
                            file_path=rel_path,
                            line=cls_node.line_start,
                        )
                    )
                    for base in node.bases:
                        base_name = _unparse(base)
                        if base_name:
                            result.relationships.append(
                                RelationshipEdge(
                                    source=cls_id,
                                    target=f"name:{base_name}",
                                    edge_type="inherits",
                                    confidence="verified",
                                    file_path=rel_path,
                                    line=cls_node.line_start,
                                )
                            )
                    for item in node.body:
                        if isinstance(item, (ast.FunctionDef, ast.AsyncFunctionDef)):
                            m_id = f"symbol:{rel_path}::{node.name}.{item.name}"
                            m_decs = [d for d in (_unparse(d) for d in item.decorator_list) if d]
                            m_node = SymbolNode(
                                id=m_id,
                                kind="method",
                                name=item.name,
                                qualified_name=f"{node.name}.{item.name}",
                                file_path=rel_path,
                                language="Python",
                                line_start=getattr(item, "lineno", 0),
                                line_end=getattr(item, "end_lineno", 0) or getattr(item, "lineno", 0),
                                signature=_format_signature(item),
                                docstring=ast.get_docstring(item),
                                decorators=m_decs,
                                complexity=_complexity(item),
                                parent=cls_id,
                            )
                            result.functions.append(m_node)
                            result.relationships.append(
                                RelationshipEdge(
                                    source=cls_id,
                                    target=m_id,
                                    edge_type="contains",
                                    confidence="verified",
                                    file_path=rel_path,
                                    line=m_node.line_start,
                                )
                            )
                            for callee, lineno in _extract_calls(item):
                                result.relationships.append(
                                    RelationshipEdge(
                                        source=m_id,
                                        target=f"name:{callee}",
                                        edge_type="covers" if is_test else "calls",
                                        confidence="inferred",
                                        file_path=rel_path,
                                        line=lineno,
                                    )
                                )
                elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    fn_id = f"symbol:{rel_path}::{node.name}"
                    decs = [d for d in (_unparse(d) for d in node.decorator_list) if d]
                    fn_node = SymbolNode(
                        id=fn_id,
                        kind="test" if (is_test and node.name.startswith("test_")) else "function",
                        name=node.name,
                        qualified_name=f"{rel_path}::{node.name}",
                        file_path=rel_path,
                        language="Python",
                        line_start=getattr(node, "lineno", 0),
                        line_end=getattr(node, "end_lineno", 0) or getattr(node, "lineno", 0),
                        signature=_format_signature(node),
                        docstring=ast.get_docstring(node),
                        decorators=decs,
                        complexity=_complexity(node),
                        parent=mod_id,
                    )
                    result.functions.append(fn_node)
                    result.relationships.append(
                        RelationshipEdge(
                            source=mod_id,
                            target=fn_id,
                            edge_type="contains",
                            confidence="verified",
                            file_path=rel_path,
                            line=fn_node.line_start,
                        )
                    )
                    for callee, lineno in _extract_calls(node):
                        result.relationships.append(
                            RelationshipEdge(
                                source=fn_id,
                                target=f"name:{callee}",
                                edge_type="covers" if is_test else "calls",
                                confidence="inferred",
                                file_path=rel_path,
                                line=lineno,
                            )
                        )

        result.dependencies = sorted(deps)
        return result

    @staticmethod
    def _collect_py_files(root: Path, files: Optional[List[str]]) -> List[str]:
        if files is not None:
            return sorted(f for f in files if f.endswith(".py"))
        out: List[str] = []
        for dirpath, dirnames, filenames in os.walk(root):
            dirnames[:] = [d for d in sorted(dirnames) if d not in IGNORED_DIRS]
            for fn in sorted(filenames):
                if fn.endswith(".py"):
                    out.append((Path(dirpath) / fn).relative_to(root).as_posix())
        return out
