"""Bounded ingestion of local Ruff JSON and coverage XML reports."""

from __future__ import annotations

import json
import math
from dataclasses import asdict, dataclass
from pathlib import Path
from xml.etree import ElementTree

MAX_REPORT_BYTES = 10_000_000
MAX_DIAGNOSTICS = 50_000


@dataclass(frozen=True, slots=True)
class LintDiagnostic:
    """One diagnostic from a Ruff JSON report."""

    code: str
    message: str
    path: str
    line: int
    column: int


@dataclass(frozen=True, slots=True)
class RuffLintReport:
    """Aggregate counts and diagnostics from a local Ruff JSON report."""

    path: Path
    diagnostics: int
    files_affected: int
    findings: tuple[LintDiagnostic, ...]


@dataclass(frozen=True, slots=True)
class CoverageReport:
    """Line and optional branch coverage totals from a Cobertura-style XML file."""

    path: Path
    lines_covered: int
    lines_valid: int
    line_percent: float
    branches_covered: int
    branches_valid: int
    branch_percent: float | None


def _read_bounded_report(path: Path | str, *, max_bytes: int) -> tuple[Path, bytes]:
    report_path = Path(path).expanduser()
    if not report_path.exists():
        raise FileNotFoundError(f"Report does not exist: {report_path}")
    if not report_path.is_file():
        raise ValueError(f"Report path is not a file: {report_path}")
    if max_bytes < 1:
        raise ValueError("Report size limit must be positive.")
    if report_path.stat().st_size > max_bytes:
        raise ValueError(f"Report exceeds the {max_bytes}-byte size limit.")
    content = report_path.read_bytes()
    if len(content) > max_bytes:
        raise ValueError(f"Report exceeds the {max_bytes}-byte size limit.")
    return report_path.resolve(), content


def parse_ruff_json_report(
    path: Path | str,
    *,
    max_bytes: int = MAX_REPORT_BYTES,
    max_diagnostics: int = MAX_DIAGNOSTICS,
) -> RuffLintReport:
    """Parse Ruff's JSON output without running Ruff or touching source files."""
    report_path, content = _read_bounded_report(path, max_bytes=max_bytes)
    if max_diagnostics < 1:
        raise ValueError("Diagnostic limit must be positive.")
    try:
        payload = json.loads(content)
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ValueError(f"Invalid Ruff JSON report: {exc}") from exc
    if not isinstance(payload, list):
        raise ValueError("Expected Ruff JSON report to contain a list of diagnostics.")
    if len(payload) > max_diagnostics:
        raise ValueError(
            f"Ruff report contains more than the {max_diagnostics}-diagnostic limit."
        )

    findings: list[LintDiagnostic] = []
    for item in payload:
        if not isinstance(item, dict):
            raise ValueError("Ruff diagnostic entries must be JSON objects.")
        location = item.get("location") or {}
        if not isinstance(location, dict):
            location = {}
        raw_line = location.get("row", 1)
        raw_column = location.get("column", 1)
        try:
            line = max(1, int(raw_line))
            column = max(1, int(raw_column))
        except (TypeError, ValueError):
            line = column = 1
        findings.append(
            LintDiagnostic(
                code=str(item.get("code") or "UNKNOWN"),
                message=str(item.get("message") or "No message supplied."),
                path=str(item.get("filename") or ""),
                line=line,
                column=column,
            )
        )

    findings.sort(key=lambda item: (item.path, item.line, item.column, item.code))
    return RuffLintReport(
        path=report_path,
        diagnostics=len(findings),
        files_affected=len({item.path for item in findings}),
        findings=tuple(findings),
    )


def parse_coverage_xml_report(
    path: Path | str,
    *,
    max_bytes: int = MAX_REPORT_BYTES,
) -> CoverageReport:
    """Parse a local Cobertura/coverage.py XML summary with bounded input."""
    report_path, content = _read_bounded_report(path, max_bytes=max_bytes)
    upper_content = content.upper()
    if b"<!DOCTYPE" in upper_content or b"<!ENTITY" in upper_content:
        raise ValueError("DTD and entity declarations are not allowed in coverage reports.")
    try:
        root = ElementTree.fromstring(content)
    except ElementTree.ParseError as exc:
        raise ValueError(f"Invalid coverage XML report: {exc}") from exc
    if root.tag != "coverage":
        raise ValueError("Expected a Cobertura-style <coverage> root element.")

    def count(name: str) -> int:
        try:
            return max(0, int(root.attrib.get(name, "0")))
        except ValueError as exc:
            raise ValueError(f"Coverage report has an invalid '{name}' value.") from exc

    lines_covered = count("lines-covered")
    lines_valid = count("lines-valid")
    branches_covered = count("branches-covered")
    branches_valid = count("branches-valid")
    line_percent = (
        round(lines_covered / lines_valid * 100, 2)
        if lines_valid
        else 0.0
    )
    branch_percent = (
        round(branches_covered / branches_valid * 100, 2)
        if branches_valid
        else None
    )
    if not math.isfinite(line_percent) or (
        branch_percent is not None and not math.isfinite(branch_percent)
    ):
        raise ValueError("Coverage report contains non-finite percentages.")

    return CoverageReport(
        path=report_path,
        lines_covered=lines_covered,
        lines_valid=lines_valid,
        line_percent=line_percent,
        branches_covered=branches_covered,
        branches_valid=branches_valid,
        branch_percent=branch_percent,
    )


def ruff_report_to_dict(report: RuffLintReport) -> dict[str, object]:
    """Convert a Ruff report into JSON-compatible values."""
    result = asdict(report)
    result["path"] = str(report.path)
    return result


def coverage_report_to_dict(report: CoverageReport) -> dict[str, object]:
    """Convert a coverage report into JSON-compatible values."""
    result = asdict(report)
    result["path"] = str(report.path)
    return result
