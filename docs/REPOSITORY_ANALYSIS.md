# Multi-Language Repository Analysis & Knowledge Graph

## Unified Intermediate Representation (IR)

Every analyzer implements `BaseAnalyzer.analyze(repository_path, files=None) -> LanguageAnalysisResult` defined in `analyzers/base.py`:

- **`SymbolNode`**: `id`, `kind` (`module`, `class`, `struct`, `interface`, `type`, `function`, `method`, `test`), `name`, `qualified_name`, `file_path`, `language`, `line_start`, `line_end`, `signature`, `docstring`, `decorators`, `complexity`, `parent`, `is_exported`.
- **`RelationshipEdge`**: `source`, `target`, `edge_type` (`contains`, `imports`, `calls`, `inherits`, `covers`), `confidence` (`verified` vs `inferred`), `file_path`, `line`.

## Language Analyzers & Support Matrix

| Language | Backend | Support Status | Notes |
|---|---|---|---|
| Python (`.py`) | Python standard library `ast` | `full` | Extracts classes, methods, functions, decorators, inheritance, calls, imports, and `test_*` coverage links. |
| TypeScript / JavaScript (`.ts`, `.tsx`, `.js`, `.jsx`, `.mjs`, `.cjs`) | TypeScript Compiler API (`ts_ast.mjs` via Node) | `full` (falls back to `partial` if Node/`typescript` missing) | Parses TSX/JSX components, classes, interfaces, type aliases, functions, calls, and imports. |
| C++ (`.cpp`, `.cc`, `.cxx`, `.hpp`, `.h`, etc.) | `clang -Xclang -ast-dump=json -fsyntax-only` | `full` / `partial` | Extracts `#include` dependencies, classes/structs, inheritance, and functions; marks `partial` when compilation diagnostics occur or `clang` is unavailable. |

Unsupported extensions never fabricate symbols; `RepositoryAnalysis.language_support` exposes explicit per-language support status to the UI and API.

## Knowledge Graph Query APIs

`services/knowledge_graph/graph.py` (`KnowledgeGraph`) provides deterministic traversal over the repository graph:
- `find_related_files(file_path)`
- `find_callers(symbol_name)`
- `find_module_dependencies(file_path)`
- `trace_execution_flows(entry_symbol, max_depth=4)`
- `find_impacted_components(target)`
- `find_tests_for_symbol(symbol_name)`
- `explore_class_hierarchy()`
