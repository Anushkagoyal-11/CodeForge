"""Unit tests for RepositoryManager and AST-based RepositoryAnalyzer."""

from __future__ import annotations

import io
import zipfile
from pathlib import Path

import pytest

from core.analyzer import AnalyzerError, RepositoryAnalyzer
from core.config import Config, redact_secrets
from core.repository_manager import (
    RepositoryError,
    RepositoryManager,
    validate_github_url,
)


def _make_config(tmp_path: Path) -> Config:
    return Config(
        base_dir=tmp_path,
        generated_dir=tmp_path / "generated",
        repos_dir=tmp_path / "generated" / "repos",
        challenges_dir=tmp_path / "generated" / "challenges",
        reports_dir=tmp_path / "generated" / "reports",
        sample_repo_dir=Path(__file__).resolve().parent.parent / "sample_repo",
        db_path=tmp_path / "generated" / "test.db",
        openai_api_key=None,
    )


def _build_zip_bytes(entries: dict[str, str]) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        for name, content in entries.items():
            zf.writestr(name, content)
    return buf.getvalue()


def test_validate_github_url_accepts_and_rejects():
    clone_url, name = validate_github_url("https://github.com/octocat/Hello-World")
    assert clone_url == "https://github.com/octocat/Hello-World.git"
    assert name == "Hello-World"

    with pytest.raises(RepositoryError):
        validate_github_url("http://github.com/octocat/Hello-World")
    with pytest.raises(RepositoryError):
        validate_github_url("file:///etc/passwd")
    with pytest.raises(RepositoryError):
        validate_github_url("https://gitlab.com/user/repo")
    with pytest.raises(RepositoryError):
        validate_github_url("")


def test_zip_ingestion_rejects_path_traversal_and_bad_archives(tmp_path: Path):
    mgr = RepositoryManager(_make_config(tmp_path))

    traversal_zip = _build_zip_bytes({"../../evil.py": "print('pwn')"})
    with pytest.raises(RepositoryError, match="Path traversal"):
        mgr.ingest_zip(traversal_zip, "evil.zip")

    with pytest.raises(RepositoryError, match="Invalid file type"):
        mgr.ingest_zip(b"123", "not_a_zip.txt")

    with pytest.raises(RepositoryError, match="Invalid ZIP"):
        mgr.ingest_zip(b"not real zip bytes", "broken.zip")


def test_zip_ingestion_filters_ignored_dirs_and_secrets(tmp_path: Path):
    mgr = RepositoryManager(_make_config(tmp_path))
    raw_zip = _build_zip_bytes(
        {
            "myproj-main/app/core.py": "def add(a: int, b: int) -> int:\n    return a + b\n",
            "myproj-main/.git/config": "[core]\n",
            "myproj-main/node_modules/pkg/index.js": "console.log(1);",
            "myproj-main/.env": "OPENAI_API_KEY=sk-1234567890123456789012345",
            "myproj-main/requirements.txt": "pytest>=8.0.0\n",
        }
    )
    ws = mgr.ingest_zip(raw_zip, "myproj.zip")
    assert "app/core.py" in ws.files
    assert "requirements.txt" in ws.files
    assert not any(".git" in f or "node_modules" in f or f.endswith(".env") for f in ws.files)
    assert any(s.endswith(".env") for s in ws.secret_files_excluded)
    assert not (ws.root_path / ".env").exists()


def test_analyzer_extracts_ast_symbols_frameworks_and_redacts_secrets(tmp_path: Path):
    cfg = _make_config(tmp_path)
    mgr = RepositoryManager(cfg)
    analyzer = RepositoryAnalyzer(cfg)

    ws = mgr.ingest_local_directory(cfg.sample_repo_dir, name="taskflow-sample")
    analysis = analyzer.analyze(ws)

    assert analysis.primary_language == "Python"
    assert "Pytest" in analysis.frameworks
    assert "pytest" in analysis.dependencies
    assert len(analysis.test_files) >= 1
    assert any("TaskScheduler" in feat for feat in analysis.existing_features)
    assert len(analysis.feature_opportunities) >= 1

    scrubbed = redact_secrets("api_key = 'sk-abcdefghijklmnopqrstuvwxyz123456'")
    assert "sk-" not in scrubbed
    assert "REDACTED" in scrubbed


def test_analyzer_rejects_empty_or_non_code_zip(tmp_path: Path):
    mgr = RepositoryManager(_make_config(tmp_path))
    empty_zip = _build_zip_bytes({".git/HEAD": "ref: refs/heads/main\n"})
    with pytest.raises(RepositoryError, match="empty"):
        mgr.ingest_zip(empty_zip, "empty.zip")
