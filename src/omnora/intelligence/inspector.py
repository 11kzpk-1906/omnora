"""Read-only, bounded source-tree inspection for OMNORA."""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass
from pathlib import Path

SOURCE_EXTENSIONS = {
    ".py", ".pyi", ".js", ".jsx", ".ts", ".tsx", ".mjs", ".cjs",
    ".java", ".kt", ".kts", ".go", ".rs", ".c", ".h", ".cc", ".cpp",
    ".hpp", ".cs", ".rb", ".php", ".swift", ".scala", ".sh", ".bash",
    ".ps1", ".sql", ".html", ".css", ".scss", ".vue", ".svelte",
}
IGNORED_DIRECTORIES = {
    ".git", ".hg", ".svn", ".venv", "venv", "node_modules", "__pycache__",
    ".mypy_cache", ".pytest_cache", ".ruff_cache", "dist", "build",
    "target", ".next", ".tox", ".idea", ".vscode",
}
MAX_FILES = 5000
MAX_FILE_BYTES = 1_000_000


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
) -> InspectionReport:
    """Inspect supported text source files without executing or modifying them.

    Symlinks and common generated/vendor directories are excluded. File count
    and per-file size are bounded to keep the command predictable on laptops.
    """
    project = Path(root).expanduser()
    if not project.exists():
        raise FileNotFoundError(f"Project path does not exist: {project}")
    if not project.is_dir():
        raise NotADirectoryError(f"Project path is not a directory: {project}")
    if max_files < 1 or max_file_bytes < 1:
        raise ValueError("Inspection limits must be positive integers.")

    extension_counts: Counter[str] = Counter()
    files_analyzed = lines_total = blank_lines = todo_markers = files_skipped = 0

    for directory, dirnames, filenames in __import__("os").walk(project, followlinks=False):
        current = Path(directory)
        dirnames[:] = sorted(
            name for name in dirnames
            if name not in IGNORED_DIRECTORIES
            and not (current / name).is_symlink()
        )
        for filename in sorted(filenames):
            candidate = current / filename
            if candidate.is_symlink() or candidate.suffix.lower() not in SOURCE_EXTENSIONS:
                continue
            if files_analyzed >= max_files:
                files_skipped += 1
                continue
            try:
                if candidate.stat().st_size > max_file_bytes:
                    files_skipped += 1
                    continue
                content = candidate.read_text(encoding="utf-8")
            except (OSError, UnicodeError):
                files_skipped += 1
                continue

            lines = content.splitlines()
            files_analyzed += 1
            lines_total += len(lines)
            blank_lines += sum(1 for line in lines if not line.strip())
            upper_content = content.upper()
            todo_markers += upper_content.count("TODO") + upper_content.count("FIXME")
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
