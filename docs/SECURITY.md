# Security Architecture & Controls

## Non-Fallback Sandbox Rule

Generated solutions and tests are **never executed on the host by default** when Docker is missing:
- `core/config.py` defaults to `prefer_docker=True` and `allow_unsafe_local_for_tests=False`.
- `core/validator.py` (`ValidationEngine`) and `evaluation/mutation/mutator.py` (`MutationTester`) check `is_docker_available()` first.
- When Docker is unavailable and `allow_unsafe_local_for_tests` is `False`, execution stops immediately and reports:
  `VALIDATION UNAVAILABLE — SANDBOX NOT AVAILABLE`.

## Hardened Docker Sandbox Command

`infrastructure/sandbox/docker_runner.py` (`build_docker_pytest_command`) isolates untrusted test execution with:
- `--rm` (ephemeral container)
- `--network=none` (zero network egress)
- `--read-only` root filesystem + `--tmpfs /tmp:rw,noexec,nosuid,size=128m`
- `--cap-drop=ALL` & `--security-opt=no-new-privileges`
- `--pids-limit=64`, `--memory=512m`, `--cpus=1`
- `--user 65534:65534` (unprivileged non-root UID/GID)
- Scoped mount of temporary working copy only (`work_dir:/workspace:rw`); host home directories and secrets are never mounted.

## Ingestion, Path Traversal & Secret Controls

- **Streaming ZIP Upload Limit**: `/api/repositories/zip` reads uploads in chunks and returns `413` immediately once `max_upload_mb` is exceeded, without buffering unbounded payloads.
- **ZIP & File Path Safety**: Symlinks, `..` traversal segments, `.git`, and absolute paths are rejected; `/api/repositories/{repo_id}/file` enforces root containment and blocks secret filenames with `403`.
- **Secret Redaction**: `redact_secrets()` scrubs API keys (`sk-...`, AWS keys, tokens) prior to database persistence, retrieval chunks, or LLM prompts. `/api/settings` exposes only masked key previews.
