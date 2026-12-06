# AI Retrieval, Grounded Tutor, and Learning Path

## Layered Code Retrieval (`CodeRetriever`)

`services/retrieval/retriever.py` avoids naive whole-repo dumps by combining four retrieval signals:

1. **Exact Symbol & File Focus**: Boosts chunks inside `focus_file` or matching camelCase/snake_case query tokens against `qualified_name` and signatures.
2. **Knowledge Graph Expansion**: Expands candidates across 1-hop `calls`, `inherits`, `imports`, and `covers` relationships from `KnowledgeGraph`.
3. **Optional Semantic Similarity**: Uses cached embeddings stored in SQLite (`embedding_cache` table) keyed by `(repo_id, file_path, symbol_name, content_hash)` when OpenAI embeddings are enabled.
4. **Context Budgeting & Secret Scrubbing**: Skips secret filenames (`.env`, `*.pem`, `credentials.json`, etc.), runs `redact_secrets()` across every returned snippet, and stops cleanly within `max_context_chars`.

## Grounded Repository Tutor (`RepositoryTutor`)

`services/repository_tutor/tutor.py` answers developer questions strictly from retrieved code chunks and Knowledge Graph evidence:

- Distinguishes **Verified Facts** (backed by exact AST/graph edges and file lines) from **Inferences** in `TutorResponse`.
- Attaches clickable `citations` (`file_path`, `symbol_name`, `line_start`, `line_end`) linked directly to the repository source viewer (`GET /api/repositories/{repo_id}/file`).
- Persists Q&A history in SQLite (`tutor_messages`) per `repo_id`.

## Teach Me This Repository (`build_learning_path`)

`services/repository_tutor/learning_path.py` generates a 10-stage interactive curriculum (`Project Overview` through `Modification Readiness`) anchored to real repository files, symbols, execution flows, and test coverage, with stage completion stored in `learning_progress`.
