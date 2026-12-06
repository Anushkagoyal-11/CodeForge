"""Lightweight SQLite/JSON-backed Repository Knowledge Graph and query services."""

from __future__ import annotations

from collections import defaultdict, deque
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional, Set, Tuple

from analyzers.base import LanguageAnalysisResult, RelationshipEdge, SymbolNode


@dataclass
class KnowledgeGraph:
    """Directed graph of repository files, symbols, dependencies, calls, and test links."""

    repo_id: str
    nodes: Dict[str, Dict[str, Any]] = field(default_factory=dict)
    edges: List[Dict[str, Any]] = field(default_factory=list)

    @classmethod
    def from_language_results(
        cls, repo_id: str, results: List[LanguageAnalysisResult]
    ) -> "KnowledgeGraph":
        graph = cls(repo_id=repo_id)

        symbol_by_name: Dict[str, List[str]] = defaultdict(list)
        file_by_module: Dict[str, str] = {}

        for res in results:
            for mod in res.modules:
                graph.nodes[mod.id] = mod.to_dict()
                dotted = mod.file_path.replace("/", ".").removesuffix(".py") if hasattr(str, "removesuffix") else (
                    mod.file_path.replace("/", ".")[:-3] if mod.file_path.endswith(".py") else mod.file_path.replace("/", ".")
                )
                file_by_module[dotted] = mod.id
                file_by_module[mod.name] = mod.id
                if dotted.endswith(".__init__"):
                    file_by_module[dotted[: -len(".__init__")]] = mod.id

            for cls_node in res.classes:
                graph.nodes[cls_node.id] = cls_node.to_dict()
                symbol_by_name[cls_node.name].append(cls_node.id)

            for fn_node in res.functions:
                graph.nodes[fn_node.id] = fn_node.to_dict()
                symbol_by_name[fn_node.name].append(fn_node.id)
                symbol_by_name[fn_node.qualified_name].append(fn_node.id)

        seen_edges: Set[Tuple[str, str, str]] = set()

        def _add_edge(edge: RelationshipEdge) -> None:
            key = (edge.source, edge.target, edge.edge_type)
            if key in seen_edges:
                return
            seen_edges.add(key)
            graph.edges.append(edge.to_dict())

        for res in results:
            for edge in res.relationships:
                target = edge.target
                confidence = edge.confidence

                # Resolve module:foo -> internal file:<path> when present
                if target.startswith("module:"):
                    mod_ref = target[len("module:") :].lstrip("./")
                    mod_norm = mod_ref.replace("/", ".")
                    resolved_file = file_by_module.get(mod_norm) or file_by_module.get(
                        mod_norm.split(".")[-1]
                    )
                    if resolved_file:
                        target = resolved_file
                        _add_edge(
                            RelationshipEdge(
                                source=edge.source,
                                target=resolved_file,
                                edge_type="depends_on",
                                confidence="verified" if mod_norm in file_by_module else "inferred",
                                file_path=edge.file_path,
                                line=edge.line,
                            )
                        )
                    else:
                        if target not in graph.nodes:
                            graph.nodes[target] = {
                                "id": target,
                                "kind": "external_module",
                                "name": mod_ref,
                                "qualified_name": mod_ref,
                                "file_path": "",
                                "language": res.language,
                                "line_start": 0,
                                "line_end": 0,
                            }

                # Resolve name:foo -> internal symbol:<file>::foo when uniquely or plausibly matched
                elif target.startswith("name:"):
                    sym_name = target[len("name:") :]
                    candidates = symbol_by_name.get(sym_name, [])
                    if candidates:
                        for cand_id in candidates[:3]:
                            _add_edge(
                                RelationshipEdge(
                                    source=edge.source,
                                    target=cand_id,
                                    edge_type=edge.edge_type,
                                    confidence="verified" if len(candidates) == 1 and edge.edge_type == "inherits" else "inferred",
                                    file_path=edge.file_path,
                                    line=edge.line,
                                )
                            )
                        continue
                    else:
                        # Skip unresolved builtin/stdlib noise like len(), print(), append()
                        if sym_name in {
                            "len",
                            "print",
                            "str",
                            "int",
                            "float",
                            "bool",
                            "list",
                            "dict",
                            "set",
                            "tuple",
                            "range",
                            "enumerate",
                            "isinstance",
                            "getattr",
                            "setattr",
                            "hasattr",
                            "append",
                            "extend",
                            "get",
                            "items",
                            "keys",
                            "values",
                            "join",
                            "strip",
                            "split",
                            "lower",
                            "upper",
                            "format",
                            "super",
                        }:
                            continue

                _add_edge(
                    RelationshipEdge(
                        source=edge.source,
                        target=target,
                        edge_type=edge.edge_type,
                        confidence=confidence,
                        file_path=edge.file_path,
                        line=edge.line,
                    )
                )

        return graph

    def to_dict(self) -> Dict[str, Any]:
        return {
            "repo_id": self.repo_id,
            "node_count": len(self.nodes),
            "edge_count": len(self.edges),
            "nodes": list(self.nodes.values()),
            "edges": self.edges,
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "KnowledgeGraph":
        nodes_raw = data.get("nodes", [])
        if isinstance(nodes_raw, list):
            nodes_map = {n["id"]: n for n in nodes_raw if isinstance(n, dict) and "id" in n}
        elif isinstance(nodes_raw, dict):
            nodes_map = nodes_raw
        else:
            nodes_map = {}
        return cls(
            repo_id=data.get("repo_id", ""),
            nodes=nodes_map,
            edges=list(data.get("edges", [])),
        )

    def _resolve_symbol_ids(self, query: str) -> List[str]:
        q = query.strip()
        if q in self.nodes:
            return [q]
        lower = q.lower()
        exact: List[str] = []
        partial: List[str] = []
        for nid, node in self.nodes.items():
            name = str(node.get("name", "")).lower()
            qual = str(node.get("qualified_name", "")).lower()
            fpath = str(node.get("file_path", "")).lower()
            if lower in {name, qual, fpath}:
                exact.append(nid)
            elif lower in name or lower in qual:
                partial.append(nid)
        return exact or partial

    def find_related_files(self, file_path: str) -> List[Dict[str, Any]]:
        file_id = file_path if file_path.startswith("file:") else f"file:{file_path}"
        related: Dict[str, Set[str]] = defaultdict(set)
        for edge in self.edges:
            src, tgt, etype = edge["source"], edge["target"], edge["edge_type"]
            src_file = self.nodes.get(src, {}).get("file_path") or (src[5:] if src.startswith("file:") else "")
            tgt_file = self.nodes.get(tgt, {}).get("file_path") or (tgt[5:] if tgt.startswith("file:") else "")
            if src == file_id or src_file == file_path:
                if tgt_file and tgt_file != file_path:
                    related[tgt_file].add(f"{etype} ({edge['confidence']})")
            elif tgt == file_id or tgt_file == file_path:
                if src_file and src_file != file_path:
                    related[src_file].add(f"incoming {etype} ({edge['confidence']})")
        return [
            {"file": fpath, "relationships": sorted(reasons)}
            for fpath, reasons in sorted(related.items())
        ]

    def find_callers(self, symbol_name: str) -> List[Dict[str, Any]]:
        target_ids = set(self._resolve_symbol_ids(symbol_name))
        results: List[Dict[str, Any]] = []
        for edge in self.edges:
            if edge["edge_type"] in {"calls", "covers"} and edge["target"] in target_ids:
                caller = self.nodes.get(edge["source"], {})
                results.append(
                    {
                        "caller_id": edge["source"],
                        "caller_name": caller.get("qualified_name") or caller.get("name") or edge["source"],
                        "file_path": edge.get("file_path") or caller.get("file_path", ""),
                        "line": edge.get("line", 0),
                        "edge_type": edge["edge_type"],
                        "confidence": edge["confidence"],
                    }
                )
        return results

    def find_module_dependencies(self, module_path: str) -> Dict[str, List[Dict[str, Any]]]:
        mod_id = module_path if module_path.startswith("file:") else f"file:{module_path}"
        outgoing: List[Dict[str, Any]] = []
        incoming: List[Dict[str, Any]] = []
        for edge in self.edges:
            if edge["edge_type"] in {"imports", "depends_on"}:
                if edge["source"] == mod_id:
                    tgt_node = self.nodes.get(edge["target"], {})
                    outgoing.append(
                        {
                            "target": tgt_node.get("file_path") or tgt_node.get("name") or edge["target"],
                            "kind": tgt_node.get("kind", "module"),
                            "edge_type": edge["edge_type"],
                            "confidence": edge["confidence"],
                        }
                    )
                elif edge["target"] == mod_id:
                    src_node = self.nodes.get(edge["source"], {})
                    incoming.append(
                        {
                            "source": src_node.get("file_path") or edge["source"],
                            "edge_type": edge["edge_type"],
                            "confidence": edge["confidence"],
                        }
                    )
        return {"depends_on": outgoing, "used_by": incoming}

    def trace_execution_flows(self, entry_symbol: str, max_depth: int = 4) -> List[List[Dict[str, Any]]]:
        start_ids = self._resolve_symbol_ids(entry_symbol)
        if not start_ids:
            return []
        call_adj: Dict[str, List[Dict[str, Any]]] = defaultdict(list)
        for edge in self.edges:
            if edge["edge_type"] == "calls":
                call_adj[edge["source"]].append(edge)

        flows: List[List[Dict[str, Any]]] = []
        start = start_ids[0]
        queue: deque[Tuple[str, List[Dict[str, Any]], Set[str]]] = deque(
            [(start, [{"symbol": self.nodes.get(start, {}).get("qualified_name", start), "confidence": "verified"}], {start})]
        )
        while queue and len(flows) < 12:
            curr, path, seen = queue.popleft()
            next_edges = call_adj.get(curr, [])
            if not next_edges or len(path) >= max_depth:
                if len(path) > 1:
                    flows.append(path)
                continue
            for edge in next_edges[:5]:
                nxt = edge["target"]
                if nxt in seen:
                    continue
                nxt_name = self.nodes.get(nxt, {}).get("qualified_name") or nxt
                new_path = path + [{"symbol": nxt_name, "confidence": edge["confidence"], "line": edge.get("line", 0)}]
                queue.append((nxt, new_path, seen | {nxt}))
        return flows

    def find_impacted_components(self, target: str) -> Dict[str, Any]:
        callers = self.find_callers(target)
        target_ids = self._resolve_symbol_ids(target)
        affected_files: Set[str] = {c["file_path"] for c in callers if c.get("file_path")}
        for tid in target_ids:
            fp = self.nodes.get(tid, {}).get("file_path")
            if fp:
                affected_files.add(fp)
                for dep in self.find_module_dependencies(fp)["used_by"]:
                    affected_files.add(dep["source"])
        tests = self.find_tests_for_symbol(target)
        return {
            "target": target,
            "direct_callers": callers,
            "affected_files": sorted(affected_files),
            "associated_tests": tests,
        }

    def find_tests_for_symbol(self, symbol_name: str) -> List[Dict[str, Any]]:
        target_ids = set(self._resolve_symbol_ids(symbol_name))
        tests: List[Dict[str, Any]] = []
        seen: Set[str] = set()
        for edge in self.edges:
            if edge["edge_type"] == "covers" and edge["target"] in target_ids:
                src_node = self.nodes.get(edge["source"], {})
                if edge["source"] not in seen:
                    seen.add(edge["source"])
                    tests.append(
                        {
                            "test_id": edge["source"],
                            "test_name": src_node.get("name", edge["source"]),
                            "file_path": src_node.get("file_path", edge.get("file_path", "")),
                            "line": edge.get("line", 0),
                            "confidence": edge["confidence"],
                        }
                    )
        return tests

    def explore_class_hierarchy(self) -> List[Dict[str, Any]]:
        hierarchies: List[Dict[str, Any]] = []
        for edge in self.edges:
            if edge["edge_type"] == "inherits":
                sub = self.nodes.get(edge["source"], {})
                sup = self.nodes.get(edge["target"], {})
                hierarchies.append(
                    {
                        "subclass": sub.get("name", edge["source"]),
                        "file_path": sub.get("file_path", edge.get("file_path", "")),
                        "base": sup.get("name") or edge["target"].replace("name:", ""),
                        "confidence": edge["confidence"],
                    }
                )
        return hierarchies
