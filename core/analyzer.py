"""AST-based repository analyzer for structure, symbols, dependencies, and feature opportunities."""

from __future__ import annotations

import ast
import json
import re
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional, Set, Tuple

from analyzers.base import LanguageAnalysisResult
from analyzers.cpp.cpp_analyzer import CppAnalyzer
from analyzers.python.python_analyzer import PythonAnalyzer
from analyzers.typescript.ts_analyzer import TypeScriptAnalyzer
from core.config import (
    Config,
    LANGUAGE_MAP,
    get_config,
    get_logger,
    is_secret_filename,
    redact_secrets,
)
from core.repository_manager import RepositoryWorkspace
from services.knowledge_graph.graph import KnowledgeGraph

logger = get_logger(__name__)

FRAMEWORK_SIGNATURES: Dict[str, str] = {
    "fastapi": "FastAPI",
    "flask": "Flask",
    "django": "Django",
    "streamlit": "Streamlit",
    "tornado": "Tornado",
    "aiohttp": "aiohttp",
    "starlette": "Starlette",
    "sqlalchemy": "SQLAlchemy",
    "pydantic": "Pydantic",
    "pytest": "Pytest",
    "unittest": "unittest",
    "click": "Click CLI",
    "typer": "Typer CLI",
    "argparse": "argparse CLI",
    "pandas": "Pandas",
    "numpy": "NumPy",
    "scipy": "SciPy",
    "sklearn": "scikit-learn",
    "torch": "PyTorch",
    "celery": "Celery",
    "redis": "Redis",
    "sqlite3": "SQLite",
    "requests": "Requests",
    "httpx": "HTTPX",
}

TODO_PATTERN = re.compile(r"#\s*(TODO|FIXME|HACK|NOTE)\s*:?\s*(.+)", re.IGNORECASE)


class AnalyzerError(Exception):
    """Raised when repository analysis fails or no analyzable code is found."""


@dataclass
class FunctionInfo:
    """Metadata for a Python function or method extracted via AST."""

    name: str
    args: List[str] = field(default_factory=list)
    return_annotation: Optional[str] = None
    docstring: Optional[str] = None
    decorators: List[str] = field(default_factory=list)
    is_async: bool = False
    line_start: int = 0
    line_end: int = 0
    complexity: int = 1

    def to_dict(self) -> Dict[str, Any]:
        return {
            "name": self.name,
            "args": self.args,
            "return_annotation": self.return_annotation,
            "docstring": self.docstring,
            "decorators": self.decorators,
            "is_async": self.is_async,
            "line_start": self.line_start,
            "line_end": self.line_end,
            "complexity": self.complexity,
        }


@dataclass
class ClassInfo:
    """Metadata for a Python class extracted via AST."""

    name: str
    bases: List[str] = field(default_factory=list)
    docstring: Optional[str] = None
    methods: List[FunctionInfo] = field(default_factory=list)
    line_start: int = 0
    line_end: int = 0

    def to_dict(self) -> Dict[str, Any]:
        return {
            "name": self.name,
            "bases": self.bases,
            "docstring": self.docstring,
            "methods": [m.to_dict() for m in self.methods],
            "line_start": self.line_start,
            "line_end": self.line_end,
        }


@dataclass
class ModuleInfo:
    """AST summary for a single Python source file."""

    path: str
    lines: int
    docstring: Optional[str] = None
    imports: List[str] = field(default_factory=list)
    classes: List[ClassInfo] = field(default_factory=list)
    functions: List[FunctionInfo] = field(default_factory=list)
    is_test: bool = False
    todos: List[str] = field(default_factory=list)
    parse_error: Optional[str] = None

    def to_dict(self) -> Dict[str, Any]:
        return {
            "path": self.path,
            "lines": self.lines,
            "docstring": self.docstring,
            "imports": self.imports,
            "classes": [c.to_dict() for c in self.classes],
            "functions": [f.to_dict() for f in self.functions],
            "is_test": self.is_test,
            "todos": self.todos,
            "parse_error": self.parse_error,
        }


@dataclass
class RepositoryAnalysis:
    """Structured analysis report produced for a repository."""

    repo_id: str
    repo_name: str
    root_path: str
    primary_language: str
    languages: Dict[str, int]
    frameworks: List[str]
    dependencies: List[str]
    directory_tree: str
    total_files: int
    total_lines: int
    important_files: List[str]
    test_files: List[str]
    modules: List[ModuleInfo]
    existing_features: List[str]
    feature_opportunities: List[Dict[str, str]]
    warnings: List[str] = field(default_factory=list)
    commit_hash: str = ""
    language_support: Dict[str, str] = field(default_factory=dict)
    language_results: List[Dict[str, Any]] = field(default_factory=list)
    knowledge_graph: Dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "repo_id": self.repo_id,
            "repo_name": self.repo_name,
            "root_path": self.root_path,
            "primary_language": self.primary_language,
            "languages": self.languages,
            "frameworks": self.frameworks,
            "dependencies": self.dependencies,
            "directory_tree": self.directory_tree,
            "total_files": self.total_files,
            "total_lines": self.total_lines,
            "important_files": self.important_files,
            "test_files": self.test_files,
            "modules": [m.to_dict() for m in self.modules],
            "existing_features": self.existing_features,
            "feature_opportunities": self.feature_opportunities,
            "warnings": self.warnings,
            "commit_hash": self.commit_hash,
            "language_support": self.language_support,
            "language_results": self.language_results,
            "knowledge_graph": self.knowledge_graph,
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "RepositoryAnalysis":
        modules: List[ModuleInfo] = []
        for m in data.get("modules", []):
            classes = [
                ClassInfo(
                    name=c["name"],
                    bases=c.get("bases", []),
                    docstring=c.get("docstring"),
                    methods=[FunctionInfo(**fn) for fn in c.get("methods", [])],
                    line_start=c.get("line_start", 0),
                    line_end=c.get("line_end", 0),
                )
                for c in m.get("classes", [])
            ]
            functions = [FunctionInfo(**fn) for fn in m.get("functions", [])]
            modules.append(
                ModuleInfo(
                    path=m["path"],
                    lines=m.get("lines", 0),
                    docstring=m.get("docstring"),
                    imports=m.get("imports", []),
                    classes=classes,
                    functions=functions,
                    is_test=m.get("is_test", False),
                    todos=m.get("todos", []),
                    parse_error=m.get("parse_error"),
                )
            )
        return cls(
            repo_id=data["repo_id"],
            repo_name=data["repo_name"],
            root_path=data["root_path"],
            primary_language=data["primary_language"],
            languages=data.get("languages", {}),
            frameworks=data.get("frameworks", []),
            dependencies=data.get("dependencies", []),
            directory_tree=data.get("directory_tree", ""),
            total_files=data.get("total_files", 0),
            total_lines=data.get("total_lines", 0),
            important_files=data.get("important_files", []),
            test_files=data.get("test_files", []),
            modules=modules,
            existing_features=data.get("existing_features", []),
            feature_opportunities=data.get("feature_opportunities", []),
            warnings=data.get("warnings", []),
            commit_hash=data.get("commit_hash", ""),
            language_support=data.get("language_support", {}),
            language_results=data.get("language_results", []),
            knowledge_graph=data.get("knowledge_graph", {}),
        )

    def non_test_modules(self) -> List[ModuleInfo]:
        return [m for m in self.modules if not m.is_test and not m.parse_error]

    def build_prompt_context(self, max_source_chars: int = 18000) -> str:
        """Build a secret-scrubbed repository summary + key source snippets for AI prompts."""
        lines = [
            f"Repository: {self.repo_name}",
            f"Primary Language: {self.primary_language}",
            f"Frameworks: {', '.join(self.frameworks) or 'Standard Library'}",
            f"Dependencies: {', '.join(self.dependencies[:25]) or 'None detected'}",
            "",
            "Directory Structure:",
            self.directory_tree,
            "",
            "Python Modules & Symbols:",
        ]
        for mod in self.non_test_modules()[:25]:
            cls_names = ", ".join(
                f"{c.name}({', '.join(m.name for m in c.methods[:6])})" for c in mod.classes[:6]
            )
            fn_names = ", ".join(f"{f.name}({', '.join(f.args)})" for f in mod.functions[:8])
            lines.append(f"- {mod.path} ({mod.lines} lines)")
            if mod.docstring:
                lines.append(f"  Doc: {mod.docstring.splitlines()[0][:120]}")
            if cls_names:
                lines.append(f"  Classes: {cls_names}")
            if fn_names:
                lines.append(f"  Functions: {fn_names}")

        if self.existing_features:
            lines.append("")
            lines.append("Existing Features:")
            for feat in self.existing_features[:12]:
                lines.append(f"- {feat}")

        if self.feature_opportunities:
            lines.append("")
            lines.append("Detected Feature Opportunities:")
            for opp in self.feature_opportunities[:8]:
                lines.append(f"- [{opp['area']}] {opp['description']} (target: {opp['target']})")

        lines.append("")
        lines.append("Key Source Files:")
        root = Path(self.root_path)
        budget = max_source_chars
        for rel_path in self.important_files:
            if budget <= 400:
                break
            if is_secret_filename(Path(rel_path).name):
                continue
            full_path = root / rel_path
            if not full_path.is_file():
                continue
            try:
                raw = full_path.read_text(encoding="utf-8", errors="replace")
            except OSError:
                continue
            scrubbed = redact_secrets(raw)
            snippet = scrubbed[: min(len(scrubbed), budget, 4500)]
            lines.append(f"\n--- FILE: {rel_path} ---\n{snippet}")
            budget -= len(snippet)

        return "\n".join(lines)


def _unparse_node(node: Optional[ast.AST]) -> Optional[str]:
    if node is None:
        return None
    try:
        return ast.unparse(node)
    except Exception:
        return None


def _compute_complexity(node: ast.AST) -> int:
    score = 1
    for child in ast.walk(node):
        if isinstance(child, (ast.If, ast.For, ast.AsyncFor, ast.While, ast.Try, ast.With, ast.AsyncWith, ast.ExceptHandler)):
            score += 1
        elif isinstance(child, ast.BoolOp):
            score += max(0, len(child.values) - 1)
    return score


def _extract_function_info(node: ast.FunctionDef | ast.AsyncFunctionDef) -> FunctionInfo:
    args: List[str] = []
    for arg in node.args.posonlyargs + node.args.args:
        if arg.arg != "self" and arg.arg != "cls":
            ann = _unparse_node(arg.annotation)
            args.append(f"{arg.arg}: {ann}" if ann else arg.arg)
    for arg in node.args.kwonlyargs:
        ann = _unparse_node(arg.annotation)
        args.append(f"{arg.arg}: {ann}" if ann else arg.arg)
    if node.args.vararg:
        args.append(f"*{node.args.vararg.arg}")
    if node.args.kwarg:
        args.append(f"**{node.args.kwarg.arg}")

    decorators = [d for d in (_unparse_node(dec) for dec in node.decorator_list) if d]
    return FunctionInfo(
        name=node.name,
        args=args,
        return_annotation=_unparse_node(node.returns),
        docstring=ast.get_docstring(node),
        decorators=decorators,
        is_async=isinstance(node, ast.AsyncFunctionDef),
        line_start=getattr(node, "lineno", 0),
        line_end=getattr(node, "end_lineno", 0) or getattr(node, "lineno", 0),
        complexity=_compute_complexity(node),
    )


def _is_test_file(rel_path: str) -> bool:
    p = Path(rel_path)
    name = p.name.lower()
    parts = [part.lower() for part in p.parts]
    return (
        name.startswith("test_")
        or name.endswith("_test.py")
        or name == "conftest.py"
        or "tests" in parts
        or "test" in parts
    )


def _build_directory_tree(files: List[str], max_lines: int = 80) -> str:
    tree: Dict[str, Any] = {}
    for rel in sorted(files):
        cursor = tree
        for part in Path(rel).parts:
            cursor = cursor.setdefault(part, {})

    rendered: List[str] = []

    def _walk(node: Dict[str, Any], prefix: str = "") -> None:
        items = sorted(node.items(), key=lambda kv: (len(kv[1]) == 0, kv[0]))
        for idx, (name, children) in enumerate(items):
            if len(rendered) >= max_lines:
                return
            is_last = idx == len(items) - 1
            connector = "└── " if is_last else "├── "
            rendered.append(f"{prefix}{connector}{name}")
            if children:
                extension = "    " if is_last else "│   "
                _walk(children, prefix + extension)

    _walk(tree)
    if len(rendered) >= max_lines:
        rendered.append("... (truncated)")
    return "\n".join(rendered)


class RepositoryAnalyzer:
    """Inspects a RepositoryWorkspace and builds a structured RepositoryAnalysis."""

    def __init__(self, config: Optional[Config] = None) -> None:
        self.config = config or get_config()

    def analyze(self, workspace: RepositoryWorkspace) -> RepositoryAnalysis:
        root = workspace.root_path
        if not workspace.files:
            raise AnalyzerError("Cannot analyze an empty repository.")

        lang_counts: Counter[str] = Counter()
        total_lines = 0
        modules: List[ModuleInfo] = []
        test_files: List[str] = []
        all_imports: Set[str] = set()
        warnings: List[str] = []

        for rel in workspace.files:
            ext = Path(rel).suffix.lower()
            lang = LANGUAGE_MAP.get(ext)
            if lang:
                lang_counts[lang] += 1

            full_path = root / rel
            if not full_path.is_file():
                continue

            if ext == ".py":
                mod_info = self._analyze_python_file(full_path, rel)
                modules.append(mod_info)
                total_lines += mod_info.lines
                all_imports.update(mod_info.imports)
                if mod_info.is_test:
                    test_files.append(rel)
            else:
                try:
                    content = full_path.read_text(encoding="utf-8", errors="replace")
                    total_lines += len(content.splitlines())
                except OSError:
                    pass
                if _is_test_file(rel):
                    test_files.append(rel)

        primary_language = self._determine_primary_language(lang_counts)
        if primary_language != "Python":
            if lang_counts.get("Python", 0) == 0:
                warnings.append(
                    f"Primary language detected is '{primary_language}'. Automated AST parsing and Pytest execution require Python source files."
                )

        if not modules and primary_language == "Unknown":
            raise AnalyzerError(
                "Unsupported repository contents: no recognized programming language source files were found."
            )

        dependencies = self._extract_dependencies(root, workspace.files)
        frameworks = self._detect_frameworks(dependencies, all_imports, workspace.files)
        important_files = self._rank_important_files(modules, workspace.files)
        existing_features = self._infer_existing_features(modules, frameworks)
        feature_opportunities = self._detect_feature_opportunities(modules, test_files)
        tree = _build_directory_tree(workspace.files)

        # Run multi-language AST analyzers and construct unified Knowledge Graph
        lang_results: List[LanguageAnalysisResult] = []
        language_support: Dict[str, str] = {}
        for sub_analyzer in (PythonAnalyzer(), TypeScriptAnalyzer(), CppAnalyzer()):
            res = sub_analyzer.analyze(root, files=workspace.files)
            if res.files:
                lang_results.append(res)
                language_support[res.language] = res.support_status
                for w in res.warnings[:5]:
                    if w not in warnings:
                        warnings.append(w)

        kg = KnowledgeGraph.from_language_results(workspace.repo_id, lang_results)

        analysis = RepositoryAnalysis(
            repo_id=workspace.repo_id,
            repo_name=workspace.name,
            root_path=str(root),
            primary_language=primary_language,
            languages=dict(lang_counts.most_common()),
            frameworks=frameworks,
            dependencies=dependencies,
            directory_tree=tree,
            total_files=len(workspace.files),
            total_lines=total_lines,
            important_files=important_files,
            test_files=sorted(test_files),
            modules=modules,
            existing_features=existing_features,
            feature_opportunities=feature_opportunities,
            warnings=warnings,
            commit_hash=workspace.commit_hash,
            language_support=language_support,
            language_results=[r.to_dict() for r in lang_results],
            knowledge_graph=kg.to_dict(),
        )
        logger.info(
            "Analyzed '%s': primary=%s, modules=%d, tests=%d, frameworks=%s",
            workspace.name,
            primary_language,
            len(modules),
            len(test_files),
            frameworks,
        )
        return analysis

    @staticmethod
    def _determine_primary_language(lang_counts: Counter[str]) -> str:
        code_langs = {
            k: v
            for k, v in lang_counts.items()
            if k not in {"Markdown", "JSON", "YAML", "TOML", "HTML", "CSS"}
        }
        if code_langs:
            return max(code_langs.items(), key=lambda item: item[1])[0]
        if lang_counts:
            return lang_counts.most_common(1)[0][0]
        return "Unknown"

    @staticmethod
    def _analyze_python_file(full_path: Path, rel_path: str) -> ModuleInfo:
        try:
            source = full_path.read_text(encoding="utf-8", errors="replace")
        except OSError as exc:
            return ModuleInfo(path=rel_path, lines=0, is_test=_is_test_file(rel_path), parse_error=str(exc))

        lines = len(source.splitlines())
        todos = [f"{m.group(1).upper()}: {m.group(2).strip()}" for m in TODO_PATTERN.finditer(source)]
        is_test = _is_test_file(rel_path)

        try:
            tree = ast.parse(source, filename=rel_path)
        except SyntaxError as exc:
            return ModuleInfo(
                path=rel_path,
                lines=lines,
                is_test=is_test,
                todos=todos,
                parse_error=f"SyntaxError line {exc.lineno}: {exc.msg}",
            )

        imports: List[str] = []
        classes: List[ClassInfo] = []
        functions: List[FunctionInfo] = []

        for node in tree.body:
            if isinstance(node, ast.Import):
                for alias in node.names:
                    imports.append(alias.name.split(".")[0])
            elif isinstance(node, ast.ImportFrom):
                if node.module:
                    imports.append(node.module.split(".")[0])
            elif isinstance(node, ast.ClassDef):
                methods = [
                    _extract_function_info(item)
                    for item in node.body
                    if isinstance(item, (ast.FunctionDef, ast.AsyncFunctionDef))
                ]
                bases = [b for b in (_unparse_node(base) for base in node.bases) if b]
                classes.append(
                    ClassInfo(
                        name=node.name,
                        bases=bases,
                        docstring=ast.get_docstring(node),
                        methods=methods,
                        line_start=getattr(node, "lineno", 0),
                        line_end=getattr(node, "end_lineno", 0) or getattr(node, "lineno", 0),
                    )
                )
            elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                functions.append(_extract_function_info(node))

        return ModuleInfo(
            path=rel_path,
            lines=lines,
            docstring=ast.get_docstring(tree),
            imports=sorted(set(imports)),
            classes=classes,
            functions=functions,
            is_test=is_test,
            todos=todos,
        )

    @staticmethod
    def _extract_dependencies(root: Path, files: List[str]) -> List[str]:
        deps: List[str] = []
        file_set = set(files)

        for req_name in ("requirements.txt", "requirements-dev.txt"):
            if req_name in file_set:
                try:
                    content = (root / req_name).read_text(encoding="utf-8", errors="replace")
                    for raw_line in content.splitlines():
                        line = raw_line.strip()
                        if not line or line.startswith("#") or line.startswith("-"):
                            continue
                        pkg = re.split(r"[=<>!~\[;]", line, maxsplit=1)[0].strip()
                        if pkg and pkg not in deps:
                            deps.append(pkg)
                except OSError:
                    pass

        if "pyproject.toml" in file_set:
            try:
                content = (root / "pyproject.toml").read_text(encoding="utf-8", errors="replace")
                in_deps = False
                for raw_line in content.splitlines():
                    line = raw_line.strip()
                    if "dependencies" in line and "=" in line:
                        in_deps = True
                    elif in_deps and line.startswith("]"):
                        in_deps = False
                    elif in_deps:
                        cleaned = line.strip("\",' ")
                        if cleaned and not cleaned.startswith("#"):
                            pkg = re.split(r"[=<>!~\[;]", cleaned, maxsplit=1)[0].strip()
                            if pkg and pkg not in deps:
                                deps.append(pkg)
            except OSError:
                pass

        if "package.json" in file_set:
            try:
                pkg_json = json.loads((root / "package.json").read_text(encoding="utf-8"))
                for section in ("dependencies", "devDependencies"):
                    for name in pkg_json.get(section, {}).keys():
                        if name not in deps:
                            deps.append(name)
            except Exception:
                pass

        return deps

    @staticmethod
    def _detect_frameworks(
        dependencies: List[str], imports: Set[str], files: List[str]
    ) -> List[str]:
        found: List[str] = []
        lower_tokens = {d.lower().replace("-", "_") for d in dependencies} | {
            imp.lower().replace("-", "_") for imp in imports
        }
        for key, label in FRAMEWORK_SIGNATURES.items():
            if key in lower_tokens and label not in found:
                found.append(label)
        if any(Path(f).name == "Dockerfile" for f in files):
            found.append("Docker")
        return found

    @staticmethod
    def _rank_important_files(modules: List[ModuleInfo], all_files: List[str]) -> List[str]:
        scored: List[Tuple[int, str]] = []
        for mod in modules:
            if mod.is_test or mod.parse_error:
                continue
            name = Path(mod.path).name
            score = mod.lines + len(mod.classes) * 40 + len(mod.functions) * 20
            if name == "__init__.py" and mod.lines < 20:
                score -= 15
            if name in {"main.py", "app.py", "cli.py", "server.py", "service.py", "engine.py"}:
                score += 50
            scored.append((score, mod.path))
        scored.sort(reverse=True)
        important = [path for _, path in scored[:12]]
        for cfg_name in ("README.md", "pyproject.toml", "requirements.txt"):
            if cfg_name in all_files and cfg_name not in important:
                important.append(cfg_name)
        return important

    @staticmethod
    def _infer_existing_features(modules: List[ModuleInfo], frameworks: List[str]) -> List[str]:
        features: List[str] = []
        for mod in modules:
            if mod.is_test or mod.parse_error:
                continue
            if mod.docstring:
                first_line = mod.docstring.splitlines()[0].strip()
                features.append(f"{mod.path}: {first_line}")
            for cls in mod.classes:
                public_methods = [m.name for m in cls.methods if not m.name.startswith("_")]
                desc = (cls.docstring.splitlines()[0].strip() if cls.docstring else "")
                method_str = f" (methods: {', '.join(public_methods[:5])})" if public_methods else ""
                features.append(
                    f"Class `{cls.name}` in {mod.path}{': ' + desc if desc else ''}{method_str}"
                )
            public_fns = [f.name for f in mod.functions if not f.name.startswith("_")]
            if public_fns and not mod.classes:
                features.append(
                    f"Module `{mod.path}` provides functions: {', '.join(public_fns[:6])}"
                )
        if frameworks and not features:
            features.append(f"Project built with {', '.join(frameworks)}")
        return features[:16]

    @staticmethod
    def _detect_feature_opportunities(
        modules: List[ModuleInfo], test_files: List[str]
    ) -> List[Dict[str, str]]:
        opportunities: List[Dict[str, str]] = []
        non_test = [m for m in modules if not m.is_test and not m.parse_error]
        test_blob = " ".join(test_files).lower()

        for mod in non_test:
            stem = Path(mod.path).stem.lower()
            if stem != "__init__" and stem not in test_blob:
                opportunities.append(
                    {
                        "area": "Test & Edge-Case Hardening",
                        "target": mod.path,
                        "description": f"`{mod.path}` has no dedicated matching test file and could benefit from input validation and boundary tests.",
                    }
                )
            for todo in mod.todos[:2]:
                opportunities.append(
                    {
                        "area": "Planned / Incomplete Work",
                        "target": mod.path,
                        "description": f"Found annotation in `{mod.path}`: {todo}",
                    }
                )
            for fn in mod.functions:
                if fn.complexity >= 5 and not fn.name.startswith("_"):
                    opportunities.append(
                        {
                            "area": "Extensibility & Resilience",
                            "target": f"{mod.path}::{fn.name}",
                            "description": f"Function `{fn.name}` (complexity {fn.complexity}) in `{mod.path}` is a strong candidate for batch processing, caching, or structured audit hooks.",
                        }
                    )
            for cls in mod.classes:
                method_names = {m.name.lower() for m in cls.methods}
                if not any(k in method_names for k in ("export", "to_dict", "to_json", "search", "filter")):
                    opportunities.append(
                        {
                            "area": "Query, Filtering & Export",
                            "target": f"{mod.path}::{cls.name}",
                            "description": f"Class `{cls.name}` in `{mod.path}` lacks structured filtering, pagination, or export utilities.",
                        }
                    )
                if not any(k in method_names for k in ("cache", "stats", "metrics", "audit")):
                    opportunities.append(
                        {
                            "area": "Observability & Caching",
                            "target": f"{mod.path}::{cls.name}",
                            "description": f"Add telemetry/audit tracking or TTL caching around `{cls.name}` operations in `{mod.path}`.",
                        }
                    )

        if not opportunities and non_test:
            target = non_test[0].path
            opportunities.append(
                {
                    "area": "Feature Extension",
                    "target": target,
                    "description": f"Extend `{target}` with a resilient batch runner, rate limiter, or structured export capability.",
                }
            )
        return opportunities[:10]
