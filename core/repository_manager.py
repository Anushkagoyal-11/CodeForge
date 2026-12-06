"""Safe repository ingestion, validation, sanitization, and isolated copying."""

from __future__ import annotations

import io
import os
import re
import shutil
import stat
import tempfile
import uuid
import zipfile
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, List, Optional, Tuple
from urllib.parse import urlparse

from git import GitCommandError, Repo

from core.config import (
    Config,
    IGNORED_DIRS,
    IGNORED_FILE_EXTENSIONS,
    get_config,
    get_logger,
    is_secret_filename,
)

logger = get_logger(__name__)

GITHUB_URL_PATTERN = re.compile(
    r"^https://github\.com/([A-Za-z0-9_.-]+)/([A-Za-z0-9_.-]+?)(?:\.git)?/?$"
)


class RepositoryError(Exception):
    """Raised when repository ingestion or validation fails."""


@dataclass
class RepositoryWorkspace:
    """Represents an ingested, read-only repository snapshot."""

    repo_id: str
    name: str
    source_type: str  # "zip" | "github" | "sample"
    source_value: str
    root_path: Path
    files: List[str] = field(default_factory=list)
    ignored_count: int = 0
    secret_files_excluded: List[str] = field(default_factory=list)
    total_bytes: int = 0
    commit_hash: str = ""
    created_at: str = field(default_factory=lambda: datetime.now(timezone.utc).isoformat())

    def to_dict(self) -> Dict[str, object]:
        return {
            "repo_id": self.repo_id,
            "name": self.name,
            "source_type": self.source_type,
            "source_value": self.source_value,
            "root_path": str(self.root_path),
            "files": self.files,
            "ignored_count": self.ignored_count,
            "secret_files_excluded": self.secret_files_excluded,
            "total_bytes": self.total_bytes,
            "commit_hash": self.commit_hash,
            "created_at": self.created_at,
        }


def validate_github_url(url: str) -> Tuple[str, str]:
    """Validate that a string is a public HTTPS GitHub repository URL.

    Returns (normalized_clone_url, repo_name).
    """
    cleaned = (url or "").strip()
    if not cleaned:
        raise RepositoryError("Please provide a GitHub repository URL.")

    parsed = urlparse(cleaned)
    if parsed.scheme != "https" or parsed.netloc.lower() != "github.com":
        raise RepositoryError(
            "Invalid GitHub URL. Only public https://github.com/<owner>/<repo> URLs are supported."
        )

    match = GITHUB_URL_PATTERN.match(cleaned)
    if not match:
        raise RepositoryError(
            "Invalid GitHub repository path. Expected format: https://github.com/<owner>/<repo>"
        )

    owner, repo = match.group(1), match.group(2)
    if owner in {".", ".."} or repo in {".", ".."}:
        raise RepositoryError("Invalid GitHub owner or repository name.")

    normalized = f"https://github.com/{owner}/{repo}.git"
    return normalized, repo


def _is_ignored_part(part: str) -> bool:
    return part in IGNORED_DIRS or part.endswith(".egg-info")


def _should_skip_relative_path(rel_parts: Tuple[str, ...]) -> Tuple[bool, str]:
    """Return (should_skip, reason) for a relative path tuple."""
    if not rel_parts:
        return True, "empty"

    for part in rel_parts[:-1]:
        if _is_ignored_part(part):
            return True, "ignored_dir"

    filename = rel_parts[-1]
    if is_secret_filename(filename):
        return True, "secret_file"

    if _is_ignored_part(filename):
        return True, "ignored_dir"

    ext = Path(filename).suffix.lower()
    if ext in IGNORED_FILE_EXTENSIONS:
        return True, "ignored_ext"

    return False, ""


def _unwrap_single_top_dir(root_path: Path) -> None:
    """If extracted archive contains only a single directory, promote its contents."""
    entries = [p for p in root_path.iterdir() if p.name != "__MACOSX"]
    if len(entries) == 1 and entries[0].is_dir() and entries[0].name not in IGNORED_DIRS:
        inner = entries[0]
        for child in list(inner.iterdir()):
            target = root_path / child.name
            shutil.move(str(child), str(target))
        shutil.rmtree(inner, ignore_errors=True)


class RepositoryManager:
    """Handles cloning, ZIP extraction, filtering, and temporary isolated copies."""

    def __init__(self, config: Optional[Config] = None) -> None:
        self.config = config or get_config()

    def _new_repo_dir(self, prefix_name: str) -> Tuple[str, Path]:
        safe_name = re.sub(r"[^A-Za-z0-9_.-]+", "-", prefix_name).strip("-") or "repo"
        repo_id = f"{safe_name[:24]}-{uuid.uuid4().hex[:8]}"
        dest = self.config.repos_dir / repo_id
        dest.mkdir(parents=True, exist_ok=True)
        return repo_id, dest

    def ingest_zip(self, zip_bytes: bytes, filename: str = "uploaded.zip") -> RepositoryWorkspace:
        """Validate and safely extract a ZIP archive into an immutable workspace snapshot."""
        if not zip_bytes:
            raise RepositoryError("Uploaded ZIP file is empty.")

        if not filename.lower().endswith(".zip"):
            raise RepositoryError("Invalid file type. Please upload a .zip archive.")

        if len(zip_bytes) > self.config.max_repo_bytes:
            raise RepositoryError(
                f"ZIP archive exceeds maximum allowed size of {self.config.max_repo_size_mb} MB."
            )

        repo_name = Path(filename).stem or "uploaded-repo"
        repo_id, dest_dir = self._new_repo_dir(repo_name)

        try:
            with zipfile.ZipFile(io.BytesIO(zip_bytes)) as zf:
                bad_member = zf.testzip()
                if bad_member is not None:
                    raise RepositoryError(f"Corrupted ZIP archive entry detected: {bad_member}")

                infos = zf.infolist()
                if not infos:
                    raise RepositoryError("ZIP archive contains no files.")

                total_uncompressed = 0
                extracted_files = 0
                zip_ignored_count = 0
                zip_secrets_excluded: List[str] = []
                dest_resolved = dest_dir.resolve()

                for info in infos:
                    member_name = info.filename
                    if not member_name or member_name.startswith("/") or member_name.startswith("\\"):
                        raise RepositoryError(
                            f"Unsafe absolute path rejected in ZIP archive: {member_name}"
                        )

                    # Reject Windows drive letters or parent traversal
                    normalized_parts = Path(member_name.replace("\\", "/")).parts
                    if any(part == ".." for part in normalized_parts) or ":" in normalized_parts[0]:
                        raise RepositoryError(
                            f"Path traversal attempt rejected in ZIP archive: {member_name}"
                        )

                    # Reject symlinks inside ZIP (Unix external_attr S_IFLNK)
                    unix_mode = (info.external_attr >> 16) & 0xFFFF
                    if stat.S_ISLNK(unix_mode):
                        raise RepositoryError(
                            f"Symbolic links are not permitted in uploaded ZIPs: {member_name}"
                        )

                    if "__MACOSX" in normalized_parts:
                        zip_ignored_count += 1
                        continue

                    skip, reason = _should_skip_relative_path(normalized_parts)
                    if skip and not info.is_dir():
                        zip_ignored_count += 1
                        if reason == "secret_file":
                            zip_secrets_excluded.append(Path(*normalized_parts).as_posix())
                        continue

                    total_uncompressed += info.file_size
                    if total_uncompressed > self.config.max_repo_bytes:
                        raise RepositoryError(
                            f"Uncompressed repository exceeds {self.config.max_repo_size_mb} MB limit."
                        )

                    target_path = (dest_dir / Path(*normalized_parts)).resolve()
                    try:
                        target_path.relative_to(dest_resolved)
                    except ValueError as exc:
                        raise RepositoryError(
                            f"Path traversal detected outside target workspace: {member_name}"
                        ) from exc

                    if info.is_dir():
                        target_path.mkdir(parents=True, exist_ok=True)
                    else:
                        extracted_files += 1
                        if extracted_files > self.config.max_files * 2:
                            raise RepositoryError(
                                f"Archive exceeds maximum file threshold ({self.config.max_files} source files)."
                            )
                        target_path.parent.mkdir(parents=True, exist_ok=True)
                        with zf.open(info, "r") as src, open(target_path, "wb") as out:
                            shutil.copyfileobj(src, out, length=65536)

            _unwrap_single_top_dir(dest_dir)
            ws = self._build_workspace(repo_id, repo_name, "zip", filename, dest_dir)
            ws.ignored_count += zip_ignored_count
            ws.secret_files_excluded.extend(zip_secrets_excluded)
            return ws
        except zipfile.BadZipFile as exc:
            shutil.rmtree(dest_dir, ignore_errors=True)
            raise RepositoryError("Invalid ZIP file: archive could not be parsed.") from exc
        except RepositoryError:
            shutil.rmtree(dest_dir, ignore_errors=True)
            raise
        except Exception as exc:
            shutil.rmtree(dest_dir, ignore_errors=True)
            raise RepositoryError(f"Failed to extract ZIP archive: {exc}") from exc

    def ingest_github(self, url: str) -> RepositoryWorkspace:
        """Clone a public GitHub repository into a clean snapshot directory."""
        clone_url, repo_name = validate_github_url(url)
        repo_id, dest_dir = self._new_repo_dir(repo_name)

        logger.info("Cloning public GitHub repository: %s -> %s", clone_url, dest_dir)
        try:
            env = os.environ.copy()
            env["GIT_TERMINAL_PROMPT"] = "0"
            repo = Repo.clone_from(
                clone_url,
                str(dest_dir),
                depth=1,
                kill_after_timeout=self.config.clone_timeout_seconds,
                env=env,
            )
            commit_hash = ""
            try:
                commit_hash = repo.head.commit.hexsha
            except Exception:
                commit_hash = ""
            # Remove .git metadata from the snapshot to save space & keep clean
            git_dir = dest_dir / ".git"
            if git_dir.exists():
                shutil.rmtree(git_dir, ignore_errors=True)

            ws = self._build_workspace(repo_id, repo_name, "github", url.strip(), dest_dir)
            ws.commit_hash = commit_hash
            return ws
        except GitCommandError as exc:
            shutil.rmtree(dest_dir, ignore_errors=True)
            msg = str(exc)
            if "timed out" in msg.lower():
                raise RepositoryError(
                    f"Cloning repository timed out after {self.config.clone_timeout_seconds}s."
                ) from exc
            raise RepositoryError(
                f"Could not clone GitHub repository '{url}'. Ensure it is public and reachable. Details: {msg}"
            ) from exc
        except RepositoryError:
            shutil.rmtree(dest_dir, ignore_errors=True)
            raise
        except Exception as exc:
            shutil.rmtree(dest_dir, ignore_errors=True)
            raise RepositoryError(f"Unexpected error cloning repository: {exc}") from exc

    def ingest_local_directory(
        self, source_dir: Path, name: Optional[str] = None, source_type: str = "sample"
    ) -> RepositoryWorkspace:
        """Copy a local directory (e.g. bundled sample_repo) into a separate snapshot."""
        src = Path(source_dir).resolve()
        if not src.exists() or not src.is_dir():
            raise RepositoryError(f"Directory does not exist: {source_dir}")

        repo_name = name or src.name
        repo_id, dest_dir = self._new_repo_dir(repo_name)

        def _ignore(directory: str, entries: List[str]) -> List[str]:
            ignored: List[str] = []
            for entry in entries:
                if _is_ignored_part(entry) or is_secret_filename(entry):
                    ignored.append(entry)
                elif Path(entry).suffix.lower() in IGNORED_FILE_EXTENSIONS:
                    ignored.append(entry)
            return ignored

        try:
            shutil.copytree(src, dest_dir, dirs_exist_ok=True, ignore=_ignore)
            return self._build_workspace(repo_id, repo_name, source_type, str(src), dest_dir)
        except RepositoryError:
            shutil.rmtree(dest_dir, ignore_errors=True)
            raise
        except Exception as exc:
            shutil.rmtree(dest_dir, ignore_errors=True)
            raise RepositoryError(f"Failed to load local repository: {exc}") from exc

    def _build_workspace(
        self,
        repo_id: str,
        name: str,
        source_type: str,
        source_value: str,
        root_path: Path,
    ) -> RepositoryWorkspace:
        """Scan extracted/cloned snapshot, enforce limits, and remove secret files."""
        files: List[str] = []
        ignored_count = 0
        secret_files_excluded: List[str] = []
        total_bytes = 0

        for dirpath, dirnames, filenames in os.walk(root_path):
            rel_dir = Path(dirpath).relative_to(root_path)
            # Prune ignored directories in-place
            kept_dirs: List[str] = []
            for d in sorted(dirnames):
                dir_path = Path(dirpath) / d
                if dir_path.is_symlink():
                    ignored_count += 1
                    dir_path.unlink(missing_ok=True)
                elif _is_ignored_part(d):
                    ignored_count += 1
                    shutil.rmtree(dir_path, ignore_errors=True)
                else:
                    kept_dirs.append(d)
            dirnames[:] = kept_dirs

            for fname in sorted(filenames):
                file_path = Path(dirpath) / fname
                if file_path.is_symlink():
                    file_path.unlink(missing_ok=True)
                    ignored_count += 1
                    continue

                rel_path = (rel_dir / fname) if str(rel_dir) != "." else Path(fname)
                skip, reason = _should_skip_relative_path(rel_path.parts)
                if skip:
                    ignored_count += 1
                    if reason == "secret_file":
                        secret_files_excluded.append(rel_path.as_posix())
                        file_path.unlink(missing_ok=True)
                    continue

                size = file_path.stat().st_size
                total_bytes += size
                if total_bytes > self.config.max_repo_bytes:
                    raise RepositoryError(
                        f"Repository exceeds maximum size limit of {self.config.max_repo_size_mb} MB."
                    )

                files.append(rel_path.as_posix())
                if len(files) > self.config.max_files:
                    raise RepositoryError(
                        f"Repository exceeds maximum allowed file count ({self.config.max_files} files)."
                    )

        if not files:
            raise RepositoryError(
                "Repository appears empty (no valid source or configuration files found after filtering)."
            )

        logger.info(
            "Ingested repo '%s' (%s): %d valid files, %d ignored, %d secret files scrubbed",
            name,
            repo_id,
            len(files),
            ignored_count,
            len(secret_files_excluded),
        )
        return RepositoryWorkspace(
            repo_id=repo_id,
            name=name,
            source_type=source_type,
            source_value=source_value,
            root_path=root_path,
            files=files,
            ignored_count=ignored_count,
            secret_files_excluded=secret_files_excluded,
            total_bytes=total_bytes,
        )

    @staticmethod
    def create_isolated_copy(source_root: Path) -> Path:
        """Create a fresh temporary working copy so the stored snapshot is never modified."""
        if not source_root.exists():
            raise RepositoryError(f"Repository snapshot not found: {source_root}")

        temp_dir = Path(tempfile.mkdtemp(prefix="codeforge_work_"))

        def _ignore(directory: str, entries: List[str]) -> List[str]:
            out: List[str] = []
            for e in entries:
                if _is_ignored_part(e) or is_secret_filename(e) or (Path(directory) / e).is_symlink():
                    out.append(e)
            return out

        shutil.copytree(source_root, temp_dir, dirs_exist_ok=True, ignore=_ignore)
        return temp_dir
