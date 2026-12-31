"""Explainable, read-only maintainability signals for Python source files."""

from __future__ import annotations

import ast
import os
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


@dataclass(frozen=True, slots=True)
class MaintainabilityFinding:
    """A source location and an explainable maintainability observation."""

    path: Path
    line: int
    subject: str
    message: str
    recommendation: str


@dataclass(frozen=True, slots=True)
class PythonAnalysisReport:
    """Aggregate Python structure metrics and non-blocking findings."""

    root: Path
    files_analyzed: int
    files_skipped: int
    syntax_errors: int
    classes: int
    functions: int
    findings: tuple[MaintainabilityFinding, ...]


_COMPLEXITY_NODES = (
    ast.If, ast.For, ast.AsyncFor, ast.While, ast.ExceptHandler,
    ast.With, ast.AsyncWith, ast.IfExp, ast.Assert,
)


def _complexity(node: ast.FunctionDef | ast.AsyncFunctionDef) -> int:
    """Return a simple branch-count estimate, not a formal complexity score."""
    score = 1
    for child in ast.walk(node):
        if isinstance(child, _COMPLEXITY_NODES):
            score += 1
        elif isinstance(child, ast.BoolOp):
            score += max(0, len(child.values) - 1)
        elif isinstance(child, ast.match_case):
            score += 1
    return score


def analyze_python_project(
    root: Path | str,
    *,
    max_files: int = MAX_FILES,
    max_file_bytes: int = MAX_FILE_BYTES,
    max_total_bytes: int = MAX_TOTAL_BYTES,
    long_function_lines: int = 50,
    complexity_threshold: int = 10,
    parameter_threshold: int = 5,
) -> PythonAnalysisReport:
    """Analyze explicitly selected Python files without executing or modifying them."""
    project = Path(root).expanduser()
    if not project.exists():
        raise FileNotFoundError(f"Project path does not exist: {project}")
    if not project.is_dir():
        raise NotADirectoryError(f"Project path is not a directory: {project}")
    if min(max_files, max_file_bytes, max_total_bytes, long_function_lines,
           complexity_threshold, parameter_threshold) < 1:
        raise ValueError("Analysis limits and thresholds must be positive integers.")

    analyzed = skipped = syntax_errors = classes = functions = 0
    total_bytes = 0
    examined = 0
    findings: list[MaintainabilityFinding] = []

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
            examined += 1
            remaining_bytes = max_total_bytes - total_bytes
            read_limit = min(max_file_bytes, remaining_bytes)
            if read_limit < 1:
                skipped += 1
                continue
            try:
                raw_source = read_bounded_bytes(candidate, max_bytes=read_limit)
            except (OSError, FileLimitExceeded):
                skipped += 1
                continue
            total_bytes += len(raw_source)
            try:
                source = raw_source.decode("utf-8")
            except UnicodeError:
                skipped += 1
                continue

            try:
                tree = ast.parse(source, filename=str(candidate))
            except SyntaxError:
                syntax_errors += 1
                skipped += 1
                continue

            analyzed += 1
            for node in ast.walk(tree):
                if isinstance(node, ast.ClassDef):
                    classes += 1
                if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    continue

                functions += 1
                end_line = getattr(node, "end_lineno", node.lineno)
                length = end_line - node.lineno + 1
                positional = len(node.args.posonlyargs) + len(node.args.args)
                if node.args.vararg:
                    positional += 1
                if node.args.kwarg:
                    positional += 1
                complexity = _complexity(node)
                relative = candidate.relative_to(project)

                if length > long_function_lines:
                    findings.append(MaintainabilityFinding(
                        relative, node.lineno, node.name,
                        f"Function spans {length} lines (threshold: {long_function_lines}).",
                        "Consider extracting cohesive helper functions.",
                    ))
                if complexity > complexity_threshold:
                    findings.append(MaintainabilityFinding(
                        relative, node.lineno, node.name,
                        f"Estimated branch complexity is {complexity} "
                        f"(threshold: {complexity_threshold}).",
                        "Consider simplifying branches or splitting responsibilities.",
                    ))
                if positional > parameter_threshold:
                    findings.append(MaintainabilityFinding(
                        relative, node.lineno, node.name,
                        f"Function declares {positional} parameters "
                        f"(threshold: {parameter_threshold}).",
                        "Consider grouping related inputs into a clear data structure.",
                    ))

    return PythonAnalysisReport(
        root=project.resolve(),
        files_analyzed=analyzed,
        files_skipped=skipped,
        syntax_errors=syntax_errors,
        classes=classes,
        functions=functions,
        findings=tuple(findings),
    )
