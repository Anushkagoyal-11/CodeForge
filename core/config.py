"""Central configuration, constants, secret redaction, and logging for CodeForge."""

from __future__ import annotations

import logging
import os
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, FrozenSet, List, Optional, Pattern, Tuple

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR / ".env")

IGNORED_DIRS: FrozenSet[str] = frozenset(
    {
        ".git",
        ".hg",
        ".svn",
        "venv",
        ".venv",
        "env",
        ".env",
        "virtualenv",
        "node_modules",
        "__pycache__",
        ".pytest_cache",
        ".mypy_cache",
        ".ruff_cache",
        ".tox",
        ".nox",
        ".eggs",
        "dist",
        "build",
        ".idea",
        ".vscode",
        ".DS_Store",
        "site-packages",
        "htmlcov",
        ".coverage",
    }
)

IGNORED_FILE_EXTENSIONS: FrozenSet[str] = frozenset(
    {
        ".pyc",
        ".pyo",
        ".pyd",
        ".so",
        ".dylib",
        ".dll",
        ".exe",
        ".bin",
        ".zip",
        ".tar",
        ".gz",
        ".whl",
        ".egg",
        ".png",
        ".jpg",
        ".jpeg",
        ".gif",
        ".ico",
        ".svg",
        ".pdf",
        ".mp4",
        ".mov",
        ".sqlite",
        ".db",
        ".lock",
    }
)

SECRET_FILENAME_PATTERNS: Tuple[str, ...] = (
    ".env",
    ".env.",
    "credentials",
    "secret",
    "id_rsa",
    "id_ed25519",
    ".pem",
    ".key",
    ".p12",
    ".pfx",
    ".npmrc",
    ".pypirc",
    ".netrc",
)

SECRET_CONTENT_REGEXES: Tuple[Tuple[Pattern[str], str], ...] = (
    (re.compile(r"sk-[A-Za-z0-9_-]{20,}"), "[REDACTED_OPENAI_KEY]"),
    (re.compile(r"ghp_[A-Za-z0-9]{20,}"), "[REDACTED_GITHUB_TOKEN]"),
    (re.compile(r"github_pat_[A-Za-z0-9_]{20,}"), "[REDACTED_GITHUB_PAT]"),
    (re.compile(r"AKIA[0-9A-Z]{16}"), "[REDACTED_AWS_KEY]"),
    (
        re.compile(r"(?i)(api[_-]?key|secret[_-]?key|password|token)\s*[:=]\s*['\"][^'\"]{8,}['\"]"),
        r"\1='[REDACTED_SECRET]'",
    ),
    (
        re.compile(r"-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----[\s\S]*?-----END (?:RSA |EC |OPENSSH )?PRIVATE KEY-----"),
        "[REDACTED_PRIVATE_KEY]",
    ),
)

LANGUAGE_MAP: Dict[str, str] = {
    ".py": "Python",
    ".js": "JavaScript",
    ".jsx": "JavaScript",
    ".ts": "TypeScript",
    ".tsx": "TypeScript",
    ".go": "Go",
    ".rs": "Rust",
    ".java": "Java",
    ".rb": "Ruby",
    ".php": "PHP",
    ".cs": "C#",
    ".cpp": "C++",
    ".c": "C",
    ".h": "C/C++ Header",
    ".sql": "SQL",
    ".sh": "Shell",
    ".yml": "YAML",
    ".yaml": "YAML",
    ".json": "JSON",
    ".toml": "TOML",
    ".md": "Markdown",
    ".html": "HTML",
    ".css": "CSS",
}


def is_secret_filename(filename: str) -> bool:
    """Return True if a filename likely holds credentials or environment secrets."""
    lower = filename.lower()
    if lower in {".env.example", ".env.template", ".env.sample"}:
        return False
    return any(
        lower == pat or lower.startswith(pat) or lower.endswith(pat)
        for pat in SECRET_FILENAME_PATTERNS
    )


def redact_secrets(text: str) -> str:
    """Scrub likely API keys, tokens, and private keys before sending text to an LLM."""
    sanitized = text
    for pattern, replacement in SECRET_CONTENT_REGEXES:
        sanitized = pattern.sub(replacement, sanitized)
    return sanitized


@dataclass
class Config:
    """Application-wide runtime configuration."""

    base_dir: Path = field(default_factory=lambda: BASE_DIR)
    generated_dir: Path = field(default_factory=lambda: BASE_DIR / "generated")
    repos_dir: Path = field(default_factory=lambda: BASE_DIR / "generated" / "repos")
    challenges_dir: Path = field(default_factory=lambda: BASE_DIR / "generated" / "challenges")
    reports_dir: Path = field(default_factory=lambda: BASE_DIR / "generated" / "reports")
    sample_repo_dir: Path = field(default_factory=lambda: BASE_DIR / "sample_repo")
    db_path: Path = field(
        default_factory=lambda: Path(
            os.getenv("CODEFORGE_DB_PATH", str(BASE_DIR / "generated" / "codeforge.db"))
        )
    )

    openai_api_key: Optional[str] = field(default_factory=lambda: os.getenv("OPENAI_API_KEY") or None)
    openai_model: str = field(default_factory=lambda: os.getenv("OPENAI_MODEL", "gpt-4o-mini"))
    openai_base_url: Optional[str] = field(default_factory=lambda: os.getenv("OPENAI_BASE_URL") or None)

    max_repo_size_mb: int = field(
        default_factory=lambda: int(os.getenv("CODEFORGE_MAX_REPO_SIZE_MB", "50"))
    )
    max_files: int = field(default_factory=lambda: int(os.getenv("CODEFORGE_MAX_FILES", "500")))
    max_file_bytes: int = field(
        default_factory=lambda: int(os.getenv("CODEFORGE_MAX_FILE_BYTES", "102400"))
    )
    test_timeout_seconds: int = field(
        default_factory=lambda: int(os.getenv("CODEFORGE_TEST_TIMEOUT_SECONDS", "30"))
    )
    clone_timeout_seconds: int = field(
        default_factory=lambda: int(os.getenv("CODEFORGE_CLONE_TIMEOUT_SECONDS", "45"))
    )
    prefer_docker: bool = field(
        default_factory=lambda: os.getenv("CODEFORGE_PREFER_DOCKER", "true").lower()
        in {"1", "true", "yes"}
    )
    docker_image: str = field(
        default_factory=lambda: os.getenv("CODEFORGE_DOCKER_IMAGE", "python:3.11-slim")
    )
    allow_unsafe_local_for_tests: bool = False
    prompt_version: str = "v2.0"
    log_level: str = field(default_factory=lambda: os.getenv("CODEFORGE_LOG_LEVEL", "INFO"))

    def __post_init__(self) -> None:
        if not self.db_path.is_absolute():
            self.db_path = self.base_dir / self.db_path
        for directory in (
            self.generated_dir,
            self.repos_dir,
            self.challenges_dir,
            self.reports_dir,
            self.db_path.parent,
        ):
            directory.mkdir(parents=True, exist_ok=True)

    @property
    def has_openai_key(self) -> bool:
        key = (self.openai_api_key or "").strip()
        return bool(key) and not key.startswith("your-")

    @property
    def max_repo_bytes(self) -> int:
        return self.max_repo_size_mb * 1024 * 1024


def get_logger(name: str, level: Optional[str] = None) -> logging.Logger:
    """Return a configured module logger."""
    logger = logging.getLogger(name)
    if not logger.handlers:
        handler = logging.StreamHandler()
        formatter = logging.Formatter(
            "%(asctime)s | %(levelname)-7s | %(name)s | %(message)s",
            datefmt="%Y-%m-%d %H:%M:%S",
        )
        handler.setFormatter(formatter)
        logger.addHandler(handler)
    resolved_level = (level or os.getenv("CODEFORGE_LOG_LEVEL", "INFO")).upper()
    logger.setLevel(getattr(logging, resolved_level, logging.INFO))
    return logger


def get_config() -> Config:
    """Create a fresh Config reflecting current environment variables."""
    return Config()
