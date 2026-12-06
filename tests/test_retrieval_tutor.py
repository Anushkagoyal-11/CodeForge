"""Tests for layered CodeRetriever, secret scrubbing, RepositoryTutor, and Teach Me path."""

from __future__ import annotations

from pathlib import Path

from core.analyzer import RepositoryAnalyzer
from core.config import Config
from core.repository_manager import RepositoryManager
from database.db import DatabaseManager
from services.repository_tutor.learning_path import build_learning_path
from services.repository_tutor.tutor import RepositoryTutor
from services.retrieval.retriever import CodeRetriever


def _seed_sample_repo(tmp_path: Path) -> Path:
    repo = tmp_path / "demo_app"
    (repo / "app").mkdir(parents=True, exist_ok=True)
    (repo / "tests").mkdir(parents=True, exist_ok=True)

    (repo / "app" / "__init__.py").write_text("", encoding="utf-8")
    (repo / "app" / "scheduler.py").write_text(
        '''"""Task scheduler queue implementation."""

class TaskQueue:
    """Manages prioritized task execution."""

    def enqueue(self, name: str, priority: int = 1) -> dict:
        if not name.strip():
            raise ValueError("Task name required")
        return {"name": name, "priority": priority}
''',
        encoding="utf-8",
    )
    (repo / "tests" / "test_scheduler.py").write_text(
        '''from app.scheduler import TaskQueue


def test_enqueue_task():
    q = TaskQueue()
    assert q.enqueue("sync", priority=3)["priority"] == 3
''',
        encoding="utf-8",
    )
    # Secrets that must NEVER leak into retrieval chunks
    (repo / ".env").write_text("OPENAI_API_KEY=sk-proj-supersecretkey1234567890abcd\n", encoding="utf-8")
    (repo / "app" / "leaked_example.py").write_text(
        'FAKE_TOKEN = "sk-proj-1234567890abcdefghijklmnop"\ndef helper():\n    return "ok"\n',
        encoding="utf-8",
    )
    return repo


def test_retriever_prioritizes_symbols_redacts_secrets_and_caches(tmp_path: Path):
    repo = _seed_sample_repo(tmp_path)
    cfg = Config(base_dir=tmp_path, db_path=tmp_path / "db.sqlite", openai_api_key="")
    db = DatabaseManager(cfg.db_path)
    ws = RepositoryManager(cfg).ingest_local_directory(repo, name="demo_app")
    analysis = RepositoryAnalyzer().analyze(ws)

    retriever = CodeRetriever(config=cfg, db=db)
    chunks = retriever.retrieve(
        analysis=analysis,
        query="How does TaskQueue enqueue prioritize tasks?",
        focus_file="app/scheduler.py",
        max_results=5,
        max_context_chars=8000,
    )

    assert len(chunks) >= 1
    assert all(".env" not in c.file_path for c in chunks)
    assert any(c.file_path == "app/scheduler.py" for c in chunks)

    # Even if an inline secret literal sits inside source, it must be redacted
    secret_chunks = retriever.retrieve(analysis, "leaked_example helper", max_results=5)
    combined = "\n".join(c.snippet for c in secret_chunks)
    assert "sk-proj-1234567890abcdefghijklmnop" not in combined

    # Embedding cache table works roundtrip
    db.save_cached_embedding(analysis.repo_id, "app/scheduler.py", "TaskQueue", "hash1", [0.1, 0.2, 0.3])
    cached = db.get_cached_embedding(analysis.repo_id, "app/scheduler.py", "TaskQueue", "hash1")
    assert cached == [0.1, 0.2, 0.3]


def test_repository_tutor_returns_grounded_citations(tmp_path: Path):
    repo = _seed_sample_repo(tmp_path)
    cfg = Config(base_dir=tmp_path, db_path=tmp_path / "db.sqlite", openai_api_key="")
    db = DatabaseManager(cfg.db_path)
    ws = RepositoryManager(cfg).ingest_local_directory(repo, name="demo_app")
    analysis = RepositoryAnalyzer().analyze(ws)

    tutor = RepositoryTutor(config=cfg, db=db)
    response = tutor.answer(
        analysis=analysis,
        question="Explain what TaskQueue.enqueue does and which tests cover it.",
        focus_file="app/scheduler.py",
        mode="fallback",
    )

    assert response.mode == "deterministic_grounded"
    assert len(response.citations) >= 1
    assert any(c["file_path"] == "app/scheduler.py" for c in response.citations)
    assert len(response.verified_facts) >= 1
    assert "TaskQueue" in response.answer_markdown or "scheduler.py" in response.answer_markdown


def test_learning_path_produces_10_stages(tmp_path: Path):
    repo = _seed_sample_repo(tmp_path)
    cfg = Config(base_dir=tmp_path, db_path=tmp_path / "db.sqlite", openai_api_key="")
    ws = RepositoryManager(cfg).ingest_local_directory(repo, name="demo_app")
    analysis = RepositoryAnalyzer().analyze(ws)

    path_data = build_learning_path(analysis, completed_stages=[1, 2])
    assert path_data["total_stages"] == 10
    assert len(path_data["stages"]) == 10
    assert path_data["completed_count"] == 2
    assert path_data["stages"][0]["completed"] is True
    assert path_data["stages"][2]["completed"] is False
    assert "knowledge_check" in path_data["stages"][0]
