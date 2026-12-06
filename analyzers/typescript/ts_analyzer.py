"""JavaScript & TypeScript analyzer backed by the TypeScript Compiler API."""

from __future__ import annotations

import json
import os
import shutil
import subprocess
from pathlib import Path
from typing import Any, Dict, List, Optional, Set

from analyzers.base import BaseAnalyzer, LanguageAnalysisResult, RelationshipEdge, SymbolNode
from core.config import BASE_DIR, IGNORED_DIRS

JS_TS_EXTENSIONS = (".ts", ".tsx", ".js", ".jsx", ".mjs", ".cjs")


def _find_node_binary() -> Optional[str]:
    found = shutil.which("node")
    if found:
        return found
    for candidate in ("/usr/local/bin/node", "/opt/homebrew/bin/node"):
        if Path(candidate).is_file():
            return candidate
    return None


def _find_ts_package() -> Optional[Path]:
    candidate = BASE_DIR / "frontend" / "node_modules" / "typescript" / "lib" / "typescript.js"
    if candidate.is_file():
        return candidate
    return None


class TypeScriptAnalyzer(BaseAnalyzer):
    """Extracts JS/TS AST symbols, imports, exports, types, and calls via TypeScript compiler API."""

    language = "TypeScript/JavaScript"

    def analyze(
        self, repository_path: Path, files: Optional[List[str]] = None
    ) -> LanguageAnalysisResult:
        root = Path(repository_path).resolve()
        target_files = self._collect_files(root, files)
        result = LanguageAnalysisResult(
            language="TypeScript/JavaScript",
            support_status="full" if target_files else "full",
            parser_backend="typescript.compiler_api",
            files=target_files,
        )
        if not target_files:
            return result

        node_bin = _find_node_binary()
        ts_path = _find_ts_package()
        ast_script = Path(__file__).resolve().parent / "ts_ast.mjs"

        if not node_bin or not ts_path or not ast_script.is_file():
            result.support_status = "partial"
            result.parser_backend = "unavailable"
            result.warnings.append(
                "TypeScript Compiler API unavailable (requires Node.js and `typescript` package). "
                "JS/TS files are listed without full AST parsing."
            )
            for rel in target_files:
                result.modules.append(
                    SymbolNode(
                        id=f"file:{rel}",
                        kind="module",
                        name=Path(rel).stem,
                        qualified_name=rel,
                        file_path=rel,
                        language="TypeScript" if rel.endswith((".ts", ".tsx")) else "JavaScript",
                    )
                )
            return result

        payload = json.dumps(
            {
                "rootDir": str(root),
                "tsPath": str(ts_path),
                "files": target_files[:250],
            }
        )
        try:
            proc = subprocess.run(
                [node_bin, str(ast_script)],
                input=payload,
                capture_output=True,
                text=True,
                timeout=20,
                shell=False,
                check=False,
            )
            if proc.returncode != 0:
                raise RuntimeError(proc.stderr.strip() or f"exit code {proc.returncode}")
            parsed = json.loads(proc.stdout)
        except Exception as exc:
            result.support_status = "partial"
            result.warnings.append(f"TypeScript AST parser failed: {exc}")
            return result

        for err in parsed.get("errors", []):
            result.warnings.append(err)

        deps: Set[str] = set()
        for item in parsed.get("results", []):
            rel = item["file"]
            lang_name = "TypeScript" if rel.endswith((".ts", ".tsx")) else "JavaScript"
            mod_id = f"file:{rel}"
            is_test = ".test." in rel.lower() or ".spec." in rel.lower() or "/tests/" in rel.lower()
            result.modules.append(
                SymbolNode(
                    id=mod_id,
                    kind="test" if is_test else "module",
                    name=Path(rel).stem,
                    qualified_name=rel,
                    file_path=rel,
                    language=lang_name,
                    line_start=1,
                    line_end=int(item.get("lines", 1)),
                )
            )

            for imp in item.get("imports", []):
                mod_name = imp["module"]
                if not mod_name.startswith("."):
                    pkg = mod_name.split("/")[0]
                    if mod_name.startswith("@") and "/" in mod_name:
                        pkg = "/".join(mod_name.split("/")[:2])
                    deps.add(pkg)
                result.imports.append(
                    {
                        "file": rel,
                        "module": mod_name,
                        "symbols": imp.get("symbols", []),
                        "line": imp.get("line", 0),
                    }
                )
                result.relationships.append(
                    RelationshipEdge(
                        source=mod_id,
                        target=f"module:{mod_name}",
                        edge_type="imports",
                        confidence="verified",
                        file_path=rel,
                        line=int(imp.get("line", 0)),
                    )
                )

            for iface in item.get("interfaces", []):
                iface_id = f"symbol:{rel}::{iface['name']}"
                result.classes.append(
                    SymbolNode(
                        id=iface_id,
                        kind="interface",
                        name=iface["name"],
                        qualified_name=f"{rel}::{iface['name']}",
                        file_path=rel,
                        language=lang_name,
                        line_start=int(iface.get("line_start", 0)),
                        line_end=int(iface.get("line_end", 0)),
                        signature=f"interface {iface['name']}",
                        parent=mod_id,
                        is_exported=bool(iface.get("is_exported", False)),
                    )
                )
                result.relationships.append(
                    RelationshipEdge(
                        source=mod_id,
                        target=iface_id,
                        edge_type="contains",
                        confidence="verified",
                        file_path=rel,
                        line=int(iface.get("line_start", 0)),
                    )
                )

            for typ in item.get("types", []):
                t_id = f"symbol:{rel}::{typ['name']}"
                result.classes.append(
                    SymbolNode(
                        id=t_id,
                        kind="type",
                        name=typ["name"],
                        qualified_name=f"{rel}::{typ['name']}",
                        file_path=rel,
                        language=lang_name,
                        line_start=int(typ.get("line_start", 0)),
                        line_end=int(typ.get("line_end", 0)),
                        signature=f"type {typ['name']}",
                        parent=mod_id,
                        is_exported=bool(typ.get("is_exported", False)),
                    )
                )

            for cls in item.get("classes", []):
                cls_id = f"symbol:{rel}::{cls['name']}"
                result.classes.append(
                    SymbolNode(
                        id=cls_id,
                        kind="class",
                        name=cls["name"],
                        qualified_name=f"{rel}::{cls['name']}",
                        file_path=rel,
                        language=lang_name,
                        line_start=int(cls.get("line_start", 0)),
                        line_end=int(cls.get("line_end", 0)),
                        signature=f"class {cls['name']}",
                        parent=mod_id,
                        is_exported=bool(cls.get("is_exported", False)),
                    )
                )
                result.relationships.append(
                    RelationshipEdge(
                        source=mod_id,
                        target=cls_id,
                        edge_type="contains",
                        confidence="verified",
                        file_path=rel,
                        line=int(cls.get("line_start", 0)),
                    )
                )
                for base in cls.get("bases", []):
                    result.relationships.append(
                        RelationshipEdge(
                            source=cls_id,
                            target=f"name:{base}",
                            edge_type="inherits",
                            confidence="verified",
                            file_path=rel,
                            line=int(cls.get("line_start", 0)),
                        )
                    )
                for m in cls.get("methods", []):
                    m_id = f"symbol:{rel}::{cls['name']}.{m['name']}"
                    result.functions.append(
                        SymbolNode(
                            id=m_id,
                            kind="method",
                            name=m["name"],
                            qualified_name=f"{cls['name']}.{m['name']}",
                            file_path=rel,
                            language=lang_name,
                            line_start=int(m.get("line_start", 0)),
                            line_end=int(m.get("line_end", 0)),
                            signature=m.get("signature", m["name"]),
                            parent=cls_id,
                        )
                    )
                    result.relationships.append(
                        RelationshipEdge(
                            source=cls_id,
                            target=m_id,
                            edge_type="contains",
                            confidence="verified",
                            file_path=rel,
                            line=int(m.get("line_start", 0)),
                        )
                    )

            for fn in item.get("functions", []):
                fn_id = f"symbol:{rel}::{fn['name']}"
                result.functions.append(
                    SymbolNode(
                        id=fn_id,
                        kind="function",
                        name=fn["name"],
                        qualified_name=f"{rel}::{fn['name']}",
                        file_path=rel,
                        language=lang_name,
                        line_start=int(fn.get("line_start", 0)),
                        line_end=int(fn.get("line_end", 0)),
                        signature=fn.get("signature", fn["name"]),
                        parent=mod_id,
                        is_exported=bool(fn.get("is_exported", False)),
                    )
                )
                result.relationships.append(
                    RelationshipEdge(
                        source=mod_id,
                        target=fn_id,
                        edge_type="contains",
                        confidence="verified",
                        file_path=rel,
                        line=int(fn.get("line_start", 0)),
                    )
                )

            for call in item.get("calls", []):
                caller_id = f"symbol:{rel}::{call['caller']}"
                result.relationships.append(
                    RelationshipEdge(
                        source=caller_id,
                        target=f"name:{call['callee']}",
                        edge_type="covers" if is_test else "calls",
                        confidence="inferred",
                        file_path=rel,
                        line=int(call.get("line", 0)),
                    )
                )

        result.dependencies = sorted(deps)
        return result

    @staticmethod
    def _collect_files(root: Path, files: Optional[List[str]]) -> List[str]:
        if files is not None:
            return sorted(f for f in files if f.endswith(JS_TS_EXTENSIONS))
        out: List[str] = []
        for dirpath, dirnames, filenames in os.walk(root):
            dirnames[:] = [d for d in sorted(dirnames) if d not in IGNORED_DIRS]
            for fn in sorted(filenames):
                if fn.endswith(JS_TS_EXTENSIONS):
                    out.append((Path(dirpath) / fn).relative_to(root).as_posix())
        return out
