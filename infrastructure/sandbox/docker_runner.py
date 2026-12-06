"""Hardened Docker sandbox command builder and availability checks."""

from __future__ import annotations

import shutil
import subprocess
from pathlib import Path
from typing import List, Optional


def is_docker_available() -> bool:
    """Return True only if Docker CLI exists and the daemon responds."""
    docker_bin = shutil.which("docker")
    if not docker_bin:
        return False
    try:
        proc = subprocess.run(
            [docker_bin, "info"],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            timeout=3,
            check=False,
        )
        return proc.returncode == 0
    except Exception:
        return False


def build_docker_pytest_command(
    work_dir: Path,
    targets: List[str],
    docker_image: str = "python:3.11-slim",
    junit_filename: Optional[str] = None,
) -> List[str]:
    """Construct a hardened non-privileged Docker command for executing untrusted tests.

    Security controls applied:
    - Non-root user (`65534:65534`)
    - Network disabled (`--network=none`)
    - Read-only root filesystem with bounded noexec tmpfs
    - Dropped Linux capabilities (`--cap-drop=ALL`) and `no-new-privileges`
    - CPU, memory, and PID limits
    - Scoped mount of temporary working copy only (never host home or docker socket)
    """
    cmd = [
        "docker",
        "run",
        "--rm",
        "--network=none",
        "--read-only",
        "--tmpfs",
        "/tmp:rw,noexec,nosuid,size=128m",
        "--cap-drop=ALL",
        "--security-opt=no-new-privileges",
        "--pids-limit=64",
        "--memory=512m",
        "--cpus=1",
        "--user",
        "65534:65534",
        "-v",
        f"{work_dir.resolve()}:/workspace:rw",
        "-w",
        "/workspace",
        "-e",
        "PYTHONPATH=/workspace",
        "-e",
        "PYTHONDONTWRITEBYTECODE=1",
        "-e",
        "HOME=/tmp",
        docker_image,
        "python",
        "-m",
        "pytest",
        "-v",
        "--tb=short",
    ]
    if junit_filename:
        cmd.append(f"--junitxml=/workspace/{junit_filename}")
    cmd.extend(targets)
    return cmd
