"""Base analyzer interface and shared intermediate representation (IR)."""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional


@dataclass
class SymbolNode:
    """Unified AST symbol representation across Python, JS/TS, and C++."""

    id: str
    kind: str  # module | class | struct | interface | type | function | method | test
    name: str
    qualified_name: str
    file_path: str
    language: str
    line_start: int = 0
    line_end: int = 0
    signature: str = ""
    docstring: Optional[str] = None
    decorators: List[str] = field(default_factory=list)
    complexity: int = 1
    parent: Optional[str] = None
    is_exported: bool = True

    def to_dict(self) -> Dict[str, Any]:
        return {
            "id": self.id,
            "kind": self.kind,
            "name": self.name,
            "qualified_name": self.qualified_name,
            "file_path": self.file_path,
            "language": self.language,
            "line_start": self.line_start,
            "line_end": self.line_end,
            "signature": self.signature,
            "docstring": self.docstring,
            "decorators": self.decorators,
            "complexity": self.complexity,
            "parent": self.parent,
            "is_exported": self.is_exported,
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "SymbolNode":
        return cls(
            id=data["id"],
            kind=data["kind"],
            name=data["name"],
            qualified_name=data.get("qualified_name", data["name"]),
            file_path=data["file_path"],
            language=data.get("language", "unknown"),
            line_start=int(data.get("line_start", 0)),
            line_end=int(data.get("line_end", 0)),
            signature=data.get("signature", ""),
            docstring=data.get("docstring"),
            decorators=list(data.get("decorators", [])),
            complexity=int(data.get("complexity", 1)),
            parent=data.get("parent"),
            is_exported=bool(data.get("is_exported", True)),
        )


@dataclass
class RelationshipEdge:
    """Directed structural or behavioral edge between repository symbols/files."""

    source: str
    target: str
    edge_type: str  # contains | imports | calls | inherits | covers | depends_on | references
    confidence: str = "verified"  # verified | inferred
    file_path: str = ""
    line: int = 0

    def to_dict(self) -> Dict[str, Any]:
        return {
            "source": self.source,
            "target": self.target,
            "edge_type": self.edge_type,
            "confidence": self.confidence,
            "file_path": self.file_path,
            "line": self.line,
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "RelationshipEdge":
        return cls(
            source=data["source"],
            target=data["target"],
            edge_type=data["edge_type"],
            confidence=data.get("confidence", "verified"),
            file_path=data.get("file_path", ""),
            line=int(data.get("line", 0)),
        )


@dataclass
class LanguageAnalysisResult:
    """Intermediate representation returned by every language analyzer."""

    language: str
    support_status: str = "full"  # full | partial | unavailable
    parser_backend: str = ""
    files: List[str] = field(default_factory=list)
    modules: List[SymbolNode] = field(default_factory=list)
    classes: List[SymbolNode] = field(default_factory=list)
    functions: List[SymbolNode] = field(default_factory=list)
    imports: List[Dict[str, Any]] = field(default_factory=list)
    dependencies: List[str] = field(default_factory=list)
    relationships: List[RelationshipEdge] = field(default_factory=list)
    warnings: List[str] = field(default_factory=list)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "language": self.language,
            "support_status": self.support_status,
            "parser_backend": self.parser_backend,
            "files": self.files,
            "modules": [m.to_dict() for m in self.modules],
            "classes": [c.to_dict() for c in self.classes],
            "functions": [f.to_dict() for f in self.functions],
            "imports": self.imports,
            "dependencies": self.dependencies,
            "relationships": [r.to_dict() for r in self.relationships],
            "warnings": self.warnings,
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "LanguageAnalysisResult":
        return cls(
            language=data["language"],
            support_status=data.get("support_status", "full"),
            parser_backend=data.get("parser_backend", ""),
            files=list(data.get("files", [])),
            modules=[SymbolNode.from_dict(m) for m in data.get("modules", [])],
            classes=[SymbolNode.from_dict(c) for c in data.get("classes", [])],
            functions=[SymbolNode.from_dict(f) for f in data.get("functions", [])],
            imports=list(data.get("imports", [])),
            dependencies=list(data.get("dependencies", [])),
            relationships=[RelationshipEdge.from_dict(r) for r in data.get("relationships", [])],
            warnings=list(data.get("warnings", [])),
        )


class BaseAnalyzer(ABC):
    """Common contract for all CodeForge language analyzers."""

    language: str = "unknown"

    @abstractmethod
    def analyze(
        self, repository_path: Path, files: Optional[List[str]] = None
    ) -> LanguageAnalysisResult:
        """Analyze matching source files in `repository_path` and return unified IR."""
