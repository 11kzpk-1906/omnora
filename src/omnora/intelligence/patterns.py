"""Conservative, read-only checks for common Python bug-prone patterns."""

from __future__ import annotations

import ast
import os
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Literal

from omnora.intelligence._bounded_files import (
    FileLimitExceeded,
    IGNORED_DIRECTORIES,
    MAX_FILE_BYTES,
    MAX_FILES,
    MAX_TOTAL_BYTES,
    read_bounded_bytes,
)


PatternSeverity = Literal["review", "warning", "info"]


@dataclass(frozen=True, slots=True)
class PatternFinding:
    """One explainable source-pattern observation."""

    rule_id: str
    severity: PatternSeverity
    path: Path
    line: int
    message: str
    recommendation: str


@dataclass(frozen=True, slots=True)
class PatternReport:
    """Aggregate results from bounded static Python pattern checks."""

    root: Path
    files_analyzed: int
    files_skipped: int
    syntax_errors: int
    findings_truncated: bool
    findings: tuple[PatternFinding, ...]


def _is_test_path(path: Path) -> bool:
    return (
        path.name.startswith("test_")
        or path.stem.endswith("_test")
        or "tests" in path.parts
    )


def _is_mutable_default(node: ast.expr) -> bool:
    if isinstance(node, (ast.List, ast.Dict, ast.Set)):
        return True
    if isinstance(node, ast.Tuple):
        return any(_is_mutable_default(item) for item in node.elts)
    return (
        isinstance(node, ast.Call)
        and isinstance(node.func, ast.Name)
        and node.func.id in {"list", "dict", "set"}
    )


def _exception_names(node: ast.expr | None) -> set[str]:
    if node is None:
        return set()
    if isinstance(node, ast.Name):
        return {node.id}
    if isinstance(node, ast.Attribute):
        return {node.attr}
    if isinstance(node, ast.Tuple):
        names: set[str] = set()
        for item in node.elts:
            names.update(_exception_names(item))
        return names
    return set()


class _PatternVisitor(ast.NodeVisitor):
    def __init__(
        self,
        path: Path,
        *,
        is_test: bool,
        max_findings: int,
        findings: list[PatternFinding],
    ) -> None:
        self.path = path
        self.is_test = is_test
        self.max_findings = max_findings
        self.findings = findings
        self.truncated = False

    def _add(
        self,
        rule_id: str,
        severity: PatternSeverity,
        line: int,
        message: str,
        recommendation: str,
    ) -> None:
        if len(self.findings) >= self.max_findings:
            self.truncated = True
            return
        self.findings.append(
            PatternFinding(
                rule_id,
                severity,
                self.path,
                line,
                message,
                recommendation,
            )
        )

    def visit_FunctionDef(self, node: ast.FunctionDef) -> None:
        defaults = node.args.defaults + [
            value for value in node.args.kw_defaults if value is not None
        ]
        if any(_is_mutable_default(value) for value in defaults):
            self._add(
                "PY001",
                "warning",
                node.lineno,
                f"Function '{node.name}' uses a mutable default argument.",
                "Use None as the default and create the mutable value inside the function.",
            )
        self.generic_visit(node)

    def visit_AsyncFunctionDef(self, node: ast.AsyncFunctionDef) -> None:
        defaults = node.args.defaults + [
            value for value in node.args.kw_defaults if value is not None
        ]
        if any(_is_mutable_default(value) for value in defaults):
            self._add(
                "PY001",
                "warning",
                node.lineno,
                f"Async function '{node.name}' uses a mutable default argument.",
                "Use None as the default and create the mutable value inside the function.",
            )
        self.generic_visit(node)

    def visit_ExceptHandler(self, node: ast.ExceptHandler) -> None:
        names = _exception_names(node.type)
        if node.type is None:
            self._add(
                "PY002",
                "warning",
                node.lineno,
                "Bare except catches every exception, including process-control exceptions.",
                "Catch the specific exception types the code can recover from.",
            )
        elif "BaseException" in names or "Exception" in names:
            self._add(
                "PY002",
                "review",
                node.lineno,
                "Broad exception handling may hide unrelated failures.",
                "Catch the narrowest useful exception types and preserve useful context.",
            )
        if len(node.body) == 1 and isinstance(node.body[0], ast.Pass):
            self._add(
                "PY003",
                "warning",
                node.lineno,
                "Exception handler silently discards the caught exception.",
                "Log, re-raise, or handle the failure explicitly.",
            )
        self.generic_visit(node)

    def visit_Call(self, node: ast.Call) -> None:
        name = ""
        if isinstance(node.func, ast.Name):
            name = node.func.id
        elif isinstance(node.func, ast.Attribute):
            name = node.func.attr
        if name in {"eval", "exec"}:
            self._add(
                "PY004",
                "review",
                node.lineno,
                f"Dynamic code execution via '{name}' requires careful input validation.",
                "Prefer explicit parsing or dispatch; never pass untrusted text "
                "to dynamic execution.",
            )
        self.generic_visit(node)

    def visit_Assert(self, node: ast.Assert) -> None:
        if not self.is_test:
            self._add(
                "PY005",
                "info",
                node.lineno,
                "Assert is used in non-test source and can be removed by optimized Python runs.",
                "Use an explicit conditional and exception for checks required at runtime.",
            )
        self.generic_visit(node)


def analyze_python_patterns(
    root: Path | str,
    *,
    max_files: int = MAX_FILES,
    max_file_bytes: int = MAX_FILE_BYTES,
    max_total_bytes: int = MAX_TOTAL_BYTES,
    max_findings: int = 1_000,
) -> PatternReport:
    """Find conservative bug-prone patterns without importing or executing code."""
    project = Path(root).expanduser()
    if not project.exists():
        raise FileNotFoundError(f"Project path does not exist: {project}")
    if not project.is_dir():
        raise NotADirectoryError(f"Project path is not a directory: {project}")
    if min(max_files, max_file_bytes, max_total_bytes, max_findings) < 1:
        raise ValueError("Analysis limits must be positive integers.")

    analyzed = skipped = syntax_errors = total_bytes = 0
    examined = 0
    findings: list[PatternFinding] = []
    findings_truncated = False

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

            analyzed += 1
            try:
                tree = ast.parse(source, filename=str(candidate))
            except SyntaxError:
                syntax_errors += 1
                skipped += 1
                continue

            visitor = _PatternVisitor(
                candidate.relative_to(project),
                is_test=_is_test_path(candidate.relative_to(project)),
                max_findings=max_findings,
                findings=findings,
            )
            visitor.visit(tree)
            findings_truncated = findings_truncated or visitor.truncated

    severity_order = {"warning": 0, "review": 1, "info": 2}
    findings.sort(
        key=lambda item: (
            severity_order[item.severity],
            str(item.path),
            item.line,
            item.rule_id,
        )
    )
    return PatternReport(
        root=project.resolve(),
        files_analyzed=analyzed,
        files_skipped=skipped,
        syntax_errors=syntax_errors,
        findings_truncated=findings_truncated,
        findings=tuple(findings),
    )

def pattern_report_to_dict(report: PatternReport) -> dict[str, object]:
    """Convert a pattern report to JSON-compatible values."""
    result = asdict(report)
    result["root"] = str(report.root)
    result["findings"] = [
        {**item, "path": str(item["path"])}
        for item in result["findings"]
    ]
    return result
