"""Static, read-only discovery of Python test files and test definitions."""

from __future__ import annotations

import ast
import os
from dataclasses import dataclass
from pathlib import Path

from omnora.intelligence.inspector import IGNORED_DIRECTORIES, MAX_FILE_BYTES, MAX_FILES

MAX_TOTAL_BYTES = 50_000_000


@dataclass(frozen=True, slots=True)
class TestFile:
    """A discovered test file and its statically identifiable test definitions."""

    path: Path
    test_functions: int
    test_classes: int


@dataclass(frozen=True, slots=True)
class TestDiscoveryReport:
    """Summary of Python test discovery without importing or running tests."""

    root: Path
    files_examined: int
    test_files: int
    test_functions: int
    test_classes: int
    files_skipped: int
    syntax_errors: int
    files: tuple[TestFile, ...]


def _is_test_file(path: Path, relative: Path) -> bool:
    return (
        path.name.startswith("test_")
        or path.stem.endswith("_test")
        or "tests" in relative.parts
    )


def discover_python_tests(
    root: Path | str,
    *,
    max_files: int = MAX_FILES,
    max_file_bytes: int = MAX_FILE_BYTES,
    max_total_bytes: int = MAX_TOTAL_BYTES,
) -> TestDiscoveryReport:
    """Discover common pytest/unittest conventions without importing test modules."""
    project = Path(root).expanduser()
    if not project.exists():
        raise FileNotFoundError(f"Project path does not exist: {project}")
    if not project.is_dir():
        raise NotADirectoryError(f"Project path is not a directory: {project}")
    if min(max_files, max_file_bytes, max_total_bytes) < 1:
        raise ValueError("Discovery limits must be positive integers.")

    examined = skipped = syntax_errors = total_bytes = 0
    discovered: list[TestFile] = []

    for directory, dirnames, filenames in os.walk(project, followlinks=False):
        current = Path(directory)
        dirnames[:] = sorted(
            name for name in dirnames
            if name not in IGNORED_DIRECTORIES and not (current / name).is_symlink()
        )
        for filename in sorted(filenames):
            candidate = current / filename
            if candidate.is_symlink() or candidate.suffix.lower() not in {".py", ".pyi"}:
                continue
            if examined >= max_files:
                skipped += 1
                continue
            try:
                size = candidate.stat().st_size
                if size > max_file_bytes or total_bytes + size > max_total_bytes:
                    skipped += 1
                    continue
                source = candidate.read_text(encoding="utf-8")
            except (OSError, UnicodeError):
                skipped += 1
                continue

            total_bytes += size
            examined += 1
            relative = candidate.relative_to(project)
            if not _is_test_file(candidate, relative):
                continue
            try:
                tree = ast.parse(source, filename=str(candidate))
            except SyntaxError:
                syntax_errors += 1
                skipped += 1
                continue

            test_functions = sum(
                1
                for node in ast.walk(tree)
                if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
                and node.name.startswith("test_")
            )
            test_classes = sum(
                1 for node in ast.walk(tree)
                if isinstance(node, ast.ClassDef) and node.name.startswith("Test")
            )
            discovered.append(
                TestFile(relative, test_functions, test_classes)
            )

    files = tuple(sorted(discovered, key=lambda item: str(item.path)))
    return TestDiscoveryReport(
        root=project.resolve(),
        files_examined=examined,
        test_files=len(files),
        test_functions=sum(item.test_functions for item in files),
        test_classes=sum(item.test_classes for item in files),
        files_skipped=skipped,
        syntax_errors=syntax_errors,
        files=files,
    )
