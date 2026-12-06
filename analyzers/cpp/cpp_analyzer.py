"""C/C++ analyzer backed by Clang AST JSON dump (`clang -Xclang -ast-dump=json`)."""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
from pathlib import Path
from typing import Any, Dict, List, Optional, Set

from analyzers.base import BaseAnalyzer, LanguageAnalysisResult, RelationshipEdge, SymbolNode
from core.config import IGNORED_DIRS

CPP_EXTENSIONS = (".cpp", ".cc", ".cxx", ".hpp", ".hh", ".h")
INCLUDE_RE = re.compile(r'^\s*#\s*include\s*([<"])([^>"]+)[>"]', re.MULTILINE)


class CppAnalyzer(BaseAnalyzer):
    """Analyzes C++ source/header files using Clang AST JSON output where available."""

    language = "C++"

    def analyze(
        self, repository_path: Path, files: Optional[List[str]] = None
    ) -> LanguageAnalysisResult:
        root = Path(repository_path).resolve()
        cpp_files = self._collect_files(root, files)
        clang_bin = shutil.which("clang++") or shutil.which("clang")

        result = LanguageAnalysisResult(
            language="C++",
            support_status="full" if (not cpp_files or clang_bin) else "partial",
            parser_backend="clang.ast_dump_json" if clang_bin else "unavailable",
            files=cpp_files,
        )
        if not cpp_files:
            return result

        if not clang_bin:
            result.support_status = "partial"
            result.warnings.append(
                "Clang compiler not found on PATH; C++ files are only partially analyzed (#include extraction only)."
            )

        deps: Set[str] = set()
        partial_files = 0

        for rel in cpp_files[:100]:
            full = root / rel
            if not full.is_file():
                continue
            try:
                source = full.read_text(encoding="utf-8", errors="replace")
            except OSError as exc:
                result.warnings.append(f"Could not read {rel}: {exc}")
                continue

            mod_id = f"file:{rel}"
            is_test = "test" in rel.lower()
            result.modules.append(
                SymbolNode(
                    id=mod_id,
                    kind="test" if is_test else "module",
                    name=Path(rel).stem,
                    qualified_name=rel,
                    file_path=rel,
                    language="C++",
                    line_start=1,
                    line_end=max(1, len(source.splitlines())),
                )
            )

            for match in INCLUDE_RE.finditer(source):
                kind_bracket, inc_target = match.group(1), match.group(2)
                if kind_bracket == "<":
                    deps.add(inc_target.split("/")[0])
                result.imports.append(
                    {"file": rel, "module": inc_target, "symbols": [], "line": 0}
                )
                result.relationships.append(
                    RelationshipEdge(
                        source=mod_id,
                        target=f"module:{inc_target}",
                        edge_type="imports",
                        confidence="verified",
                        file_path=rel,
                    )
                )

            if not clang_bin:
                partial_files += 1
                continue

            ast_json, err = self._run_clang_ast(clang_bin, full, root)
            if err:
                partial_files += 1
                result.warnings.append(f"Clang AST partial/skipped for {rel}: {err}")
            if ast_json:
                self._walk_clang_ast(ast_json, rel, full, mod_id, is_test, result)

        if partial_files > 0:
            result.support_status = "partial"
        result.dependencies = sorted(deps)
        return result

    @staticmethod
    def _run_clang_ast(
        clang_bin: str, file_path: Path, root: Path
    ) -> tuple[Optional[Dict[str, Any]], Optional[str]]:
        cmd = [
            clang_bin,
            "-Xclang",
            "-ast-dump=json",
            "-fsyntax-only",
            "-std=c++17",
            "-I",
            str(root),
            str(file_path),
        ]
        try:
            proc = subprocess.run(
                cmd,
                capture_output=True,
                text=True,
                timeout=12,
                shell=False,
                check=False,
            )
            if not proc.stdout.strip():
                return None, (proc.stderr.strip()[:200] or "empty AST output")
            data = json.loads(proc.stdout)
            err_note = None
            if proc.returncode != 0 and proc.stderr.strip():
                err_note = proc.stderr.strip().splitlines()[0][:180]
            return data, err_note
        except Exception as exc:
            return None, str(exc)[:180]

    @staticmethod
    def _extract_file_from_node(node: Dict[str, Any]) -> str:
        loc = node.get("loc", {})
        if isinstance(loc, dict):
            f = loc.get("file") or loc.get("expansionLoc", {}).get("file")
            if f:
                return str(f)
        rng = node.get("range", {})
        if isinstance(rng, dict):
            begin = rng.get("begin", {})
            if isinstance(begin, dict):
                f = begin.get("file") or begin.get("expansionLoc", {}).get("file")
                if f:
                    return str(f)
        return ""

    @classmethod
    def _node_belongs_to_file(
        cls, node: Dict[str, Any], target_abs: str, rel: str, inherited_file: str = ""
    ) -> bool:
        loc = node.get("loc", {})
        if isinstance(loc, dict) and loc.get("includedFrom"):
            return False
        file_str = cls._extract_file_from_node(node) or inherited_file
        if not file_str:
            return False
        try:
            return Path(file_str).resolve() == Path(target_abs).resolve() or file_str.endswith(rel)
        except Exception:
            return file_str.endswith(rel)

    def _walk_clang_ast(
        self,
        root_ast: Dict[str, Any],
        rel: str,
        full: Path,
        mod_id: str,
        is_test: bool,
        result: LanguageAnalysisResult,
    ) -> None:
        target_abs = str(full.resolve())

        def _line(node: Dict[str, Any]) -> int:
            loc = node.get("loc", {})
            return int(loc.get("line") or node.get("range", {}).get("begin", {}).get("line") or 0)

        def _end_line(node: Dict[str, Any]) -> int:
            return int(node.get("range", {}).get("end", {}).get("line") or _line(node))

        active_file = ""

        def _visit(
            node: Dict[str, Any],
            ns_prefix: str = "",
            parent_cls_id: Optional[str] = None,
            inherited_file: str = "",
        ) -> None:
            nonlocal active_file
            if not isinstance(node, dict):
                return
            explicit_file = self._extract_file_from_node(node)
            if explicit_file:
                active_file = explicit_file
            cur_file = explicit_file or inherited_file or active_file

            kind = node.get("kind", "")
            name = node.get("name", "")
            in_file = self._node_belongs_to_file(node, target_abs, rel, cur_file)

            if kind == "NamespaceDecl" and name:
                next_ns = f"{ns_prefix}::{name}" if ns_prefix else name
                for ch in node.get("inner", []):
                    _visit(ch, next_ns, parent_cls_id, cur_file)
                return

            if kind == "CXXRecordDecl" and name and node.get("completeDefinition") and in_file:
                tag = node.get("tagUsed", "class")
                qual = f"{ns_prefix}::{name}" if ns_prefix else name
                cls_id = f"symbol:{rel}::{qual}"
                result.classes.append(
                    SymbolNode(
                        id=cls_id,
                        kind="struct" if tag == "struct" else "class",
                        name=name,
                        qualified_name=qual,
                        file_path=rel,
                        language="C++",
                        line_start=_line(node),
                        line_end=_end_line(node),
                        signature=f"{tag} {qual}",
                        parent=mod_id,
                    )
                )
                result.relationships.append(
                    RelationshipEdge(
                        source=mod_id,
                        target=cls_id,
                        edge_type="contains",
                        confidence="verified",
                        file_path=rel,
                        line=_line(node),
                    )
                )
                for base in node.get("bases", []):
                    base_type = base.get("type", {}).get("qualType", "")
                    if base_type:
                        base_name = base_type.split()[-1]
                        result.relationships.append(
                            RelationshipEdge(
                                source=cls_id,
                                target=f"name:{base_name}",
                                edge_type="inherits",
                                confidence="verified",
                                file_path=rel,
                                line=_line(node),
                            )
                        )
                for ch in node.get("inner", []):
                    _visit(ch, ns_prefix, cls_id, cur_file)
                return

            if kind in {"FunctionDecl", "CXXMethodDecl"} and name and in_file:
                qual = f"{ns_prefix}::{name}" if ns_prefix else name
                fn_id = f"symbol:{rel}::{qual}"
                sig = node.get("type", {}).get("qualType", "")
                result.functions.append(
                    SymbolNode(
                        id=fn_id,
                        kind="method" if kind == "CXXMethodDecl" else "function",
                        name=name,
                        qualified_name=qual,
                        file_path=rel,
                        language="C++",
                        line_start=_line(node),
                        line_end=_end_line(node),
                        signature=f"{name} {sig}".strip(),
                        parent=parent_cls_id or mod_id,
                    )
                )
                result.relationships.append(
                    RelationshipEdge(
                        source=parent_cls_id or mod_id,
                        target=fn_id,
                        edge_type="contains",
                        confidence="verified",
                        file_path=rel,
                        line=_line(node),
                    )
                )
                return

            for ch in node.get("inner", []):
                _visit(ch, ns_prefix, parent_cls_id, cur_file)

        for top in root_ast.get("inner", []):
            _visit(top, "", None, active_file)

    @staticmethod
    def _collect_files(root: Path, files: Optional[List[str]]) -> List[str]:
        if files is not None:
            return sorted(f for f in files if f.endswith(CPP_EXTENSIONS))
        out: List[str] = []
        for dirpath, dirnames, filenames in os.walk(root):
            dirnames[:] = [d for d in sorted(dirnames) if d not in IGNORED_DIRS]
            for fn in sorted(filenames):
                if fn.endswith(CPP_EXTENSIONS):
                    out.append((Path(dirpath) / fn).relative_to(root).as_posix())
        return out
