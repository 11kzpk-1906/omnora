"""Read-only, bounded source-tree inspection for OMNORA."""

from __future__ import annotations

import os
from collections import Counter
from dataclasses import dataclass
from pathlib import Path

from omnora.intelligence._bounded_files import (
    IGNORED_DIRECTORIES,
    MAX_FILE_BYTES,
    MAX_FILES,
    MAX_TOTAL_BYTES,
    FileLimitExceeded,
    read_bounded_bytes,
)
from omnora.intelligence._native import count_markers

SOURCE_EXTENSIONS = {
    ".py", ".pyi", ".js", ".jsx", ".ts", ".tsx", ".mjs", ".cjs",
    ".java", ".kt", ".kts", ".go", ".rs", ".c", ".h", ".cc", ".cpp",
    ".hpp", ".cs", ".rb", ".php", ".swift", ".scala", ".sh", ".bash",
    ".ps1", ".sql", ".html", ".css", ".scss", ".vue", ".svelte",
}


@dataclass(frozen=True, slots=True)
class InspectionReport:
    """Aggregate metrics from a bounded, read-only source inspection."""

    root: Path
    files_analyzed: int
    lines_total: int
    blank_lines: int
    todo_markers: int
    files_skipped: int
    extension_counts: tuple[tuple[str, int], ...]


def inspect_project(
    root: Path | str,
    *,
    max_files: int = MAX_FILES,
    max_file_bytes: int = MAX_FILE_BYTES,
    max_total_bytes: int = MAX_TOTAL_BYTES,
) -> InspectionReport:
    """Inspect supported text source files without executing or modifying them."""
    project = Path(root).expanduser()
    if not project.exists():
        raise FileNotFoundError(f"Project path does not exist: {project}")
    if not project.is_dir():
        raise NotADirectoryError(f"Project path is not a directory: {project}")
    if min(max_files, max_file_bytes, max_total_bytes) < 1:
        raise ValueError("Inspection limits must be positive integers.")

    extension_counts: Counter[str] = Counter()
    files_analyzed = lines_total = blank_lines = todo_markers = files_skipped = 0
    files_examined = 0
    total_bytes = 0

    for directory, dirnames, filenames in os.walk(project, followlinks=False):
        current = Path(directory)
        dirnames[:] = sorted(
            name for name in dirnames
            if name not in IGNORED_DIRECTORIES and not (current / name).is_symlink()
        )
        for filename in sorted(filenames):
            candidate = current / filename
            if candidate.is_symlink() or candidate.suffix.lower() not in SOURCE_EXTENSIONS:
                continue
            if files_examined >= max_files:
                files_skipped += 1
                continue
            files_examined += 1
            remaining_bytes = max_total_bytes - total_bytes
            read_limit = min(max_file_bytes, remaining_bytes)
            if read_limit < 1:
                files_skipped += 1
                continue
            try:
                raw_content = read_bounded_bytes(candidate, max_bytes=read_limit)
            except (OSError, FileLimitExceeded):
                files_skipped += 1
                continue
            total_bytes += len(raw_content)
            try:
                content = raw_content.decode("utf-8")
            except UnicodeError:
                files_skipped += 1
                continue

            lines = content.splitlines()
            files_analyzed += 1
            lines_total += len(lines)
            blank_lines += sum(1 for line in lines if not line.strip())
            todo_count, fixme_count = count_markers(content, raw_bytes=raw_content)
            todo_markers += todo_count + fixme_count
            extension_counts[candidate.suffix.lower()] += 1

    return InspectionReport(
        root=project.resolve(),
        files_analyzed=files_analyzed,
        lines_total=lines_total,
        blank_lines=blank_lines,
        todo_markers=todo_markers,
        files_skipped=files_skipped,
        extension_counts=tuple(sorted(extension_counts.items())),
    )
