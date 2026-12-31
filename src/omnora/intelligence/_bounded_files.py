"""Shared constants and bounded reads for local source scanners."""

from __future__ import annotations

from pathlib import Path

MAX_FILES = 5_000
MAX_FILE_BYTES = 1_000_000
MAX_TOTAL_BYTES = 50_000_000

IGNORED_DIRECTORIES = {
    ".git", ".hg", ".svn", ".venv", "venv", "node_modules", "__pycache__",
    ".mypy_cache", ".pytest_cache", ".ruff_cache", "dist", "build",
    "target", ".next", ".tox", ".idea", ".vscode",
}


class FileLimitExceeded(ValueError):
    """Raised when a source file exceeds the active byte budget."""


def read_bounded_bytes(path: Path, *, max_bytes: int) -> bytes:
    """Read at most max_bytes, including when a file grows after the size check."""
    if max_bytes < 1:
        raise ValueError("File size limit must be positive.")
    if path.stat().st_size > max_bytes:
        raise FileLimitExceeded(f"File exceeds the {max_bytes}-byte size limit.")

    with path.open("rb") as stream:
        content = stream.read(max_bytes + 1)
    if len(content) > max_bytes:
        raise FileLimitExceeded(f"File exceeds the {max_bytes}-byte size limit.")
    return content
