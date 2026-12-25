"""Static, bounded discovery of Python tests without importing project code."""

from __future__ import annotations

import ast
import os
from dataclasses import dataclass
from pathlib import Path

from omnora.intelligence.inspector import IGNORED_DIRECTORIES, MAX_FILE_BYTES, MAX_FILES


@dataclass(frozen=True, slots=True)
class TestFile:
    """Test-related structure discovered in one Python file."""

    path: Path
    test_cases: int
    test_classes: int
    framework: str


@dataclass(frozen=True, slots=True)
class TestDiscoveryReport:
    """Aggregate test discovery results and scan-coverage information."""

    root: Path
    files_scanned: int
    files_skipped: int
    syntax_errors: int
    test_files: int
    test_cases: int
    test_classes: int
    pytest_files: int
    unittest_files: int
    files: tuple[TestFile, ...]


def discover_python_tests(
    root: Path | str,
    *,
    max_files: int = MAX_FILES,
    max_file_bytes: int = MAX_FILE_BYTES,
) -> TestDiscoveryReport:
    """Find Python test conventions using AST only; never import or execute code."""
    project = Path(root).expanduser()
    if not project.exists():
        raise FileNotFoundError(f"Project path does not exist: {project}")
    if not project.is_dir():
        raise NotADirectoryError(f"Project path is not a directory: {project}")
    if min(max_files, max_file_bytes) < 1:
        raise ValueError("Discovery limits must be positive integers.")

    scanned = skipped = syntax_errors = cases = classes = 0
    pytest_files = unittest_files = 0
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
            if scanned + skipped >= max_files:
                skipped += 1
                continue
            try:
                if candidate.stat().st_size > max_file_bytes:
                    skipped += 1
                    continue
                source = candidate.read_text(encoding="utf-8")
            except (OSError, UnicodeError):
                skipped += 1
                continue

            try:
                tree = ast.parse(source, filename=str(candidate))
            except SyntaxError:
                syntax_errors += 1
                skipped += 1
                continue

            scanned += 1
            is_test_filename = (
                candidate.name.startswith("test_")
                or candidate.name.endswith("_test.py")
            )
            test_functions = [
                node for node in ast.walk(tree)
                if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
                and node.name.startswith("test_")
            ]
            test_class_nodes = [
                node for node in ast.walk(tree)
                if isinstance(node, ast.ClassDef)
                and node.name.startswith("Test")
            ]
            pytest_indicator = any(
                isinstance(node, (ast.Import, ast.ImportFrom))
                and (
                    (isinstance(node, ast.Import) and any(
                        alias.name == "pytest" or alias.name.startswith("pytest.")
                        for alias in node.names
                    ))
                    or (isinstance(node, ast.ImportFrom) and node.module
                        and (node.module == "pytest" or node.module.startswith("pytest.")))
                )
                for node in ast.walk(tree)
            )
            unittest_indicator = any(
                isinstance(node, ast.Import, ast.ImportFrom)
                and (
                    (isinstance(node, ast.Import) and any(
                        alias.name == "unittest" or alias.name.startswith("unittest.")
                        for alias in node.names
                    ))
                    or (isinstance(node, ast.ImportFrom) and node.module
                        and (node.module == "unittest" or node.module.startswith("unittest.")))
                )
                for node in ast.walk(tree)
            )

            if not (is_test_filename or test_functions or test_class_nodes):
                continue

            file_cases = len(test_functions)
            file_classes = len(test_class_nodes)
            frameworks = []
            if pytest_indicator:
                frameworks.append("pytest")
            if unittest_indicator:
                frameworks.append("unittest")
            framework = ", ".join(frameworks) if frameworks else "convention/unknown"
            if pytest_indicator:
                pytest_files += 1
            if unittest_indicator:
                unittest_files += 1
            cases += file_cases
            classes += file_classes
            discovered.append(
                TestFile(
                    path=candidate.relative_to(project),
                    test_cases=file_cases,
                    test_classes=file_classes,
                    framework=framework,
                )
            )

    discovered.sort(key=lambda item: str(item.path).casefold())
    return TestDiscoveryReport(
        root=project.resolve(),
        files_scanned=scanned,
        files_skipped=skipped,
        syntax_errors=syntax_errors,
        test_files=len(discovered),
        test_cases=cases,
        test_classes=classes,
        pytest_files=pytest_files,
        unittest_files=unittest_files,
        files=tuple(discovered),
    )
