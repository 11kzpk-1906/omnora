"""Bounded parsing of locally supplied JUnit XML test reports."""

from __future__ import annotations

import json
import math
from dataclasses import asdict, dataclass
from pathlib import Path
from xml.etree import ElementTree

MAX_REPORT_BYTES = 10_000_000


@dataclass(frozen=True, slots=True)
class TestResultReport:
    """Aggregate outcome counts from a JUnit XML report."""

    path: Path
    test_cases: int
    passed: int
    failures: int
    errors: int
    skipped: int
    duration_seconds: float


def parse_junit_report(
    path: Path | str,
    *,
    max_bytes: int = MAX_REPORT_BYTES,
) -> TestResultReport:
    """Read a JUnit XML report; never execute tests or load external entities."""
    report_path = Path(path).expanduser()
    if not report_path.exists():
        raise FileNotFoundError(f"Test report does not exist: {report_path}")
    if not report_path.is_file():
        raise ValueError(f"Test report path is not a file: {report_path}")
    if max_bytes < 1:
        raise ValueError("Report size limit must be positive.")
    try:
        if report_path.stat().st_size > max_bytes:
            raise ValueError(f"Test report exceeds the {max_bytes}-byte size limit.")
        content = report_path.read_bytes()
    except OSError:
        raise
    if len(content) > max_bytes:
        raise ValueError(f"Test report exceeds the {max_bytes}-byte size limit.")
    upper_content = content.upper()
    if b"<!DOCTYPE" in upper_content or b"<!ENTITY" in upper_content:
        raise ValueError("DTD and entity declarations are not allowed in test reports.")

    try:
        root = ElementTree.fromstring(content)
    except ElementTree.ParseError as exc:
        raise ValueError(f"Invalid JUnit XML report: {exc}") from exc

    if root.tag not in {"testsuite", "testsuites"}:
        raise ValueError("Expected a JUnit <testsuite> or <testsuites> root element.")

    cases = list(root.iter("testcase"))
    failures = errors = skipped = 0
    duration = 0.0
    for case in cases:
        children = list(case)
        if any(child.tag == "error" for child in children):
            errors += 1
        elif any(child.tag == "failure" for child in children):
            failures += 1
        elif any(child.tag == "skipped" for child in children):
            skipped += 1
        raw_time = case.attrib.get("time", "0")
        try:
            case_duration = float(raw_time)
        except ValueError:
            case_duration = 0.0
        if math.isfinite(case_duration) and case_duration >= 0:
            duration += case_duration

    total = len(cases)
    return TestResultReport(
        path=report_path.resolve(),
        test_cases=total,
        passed=total - failures - errors - skipped,
        failures=failures,
        errors=errors,
        skipped=skipped,
        duration_seconds=round(duration, 6),
    )


def result_report_to_dict(report: TestResultReport) -> dict[str, object]:
    """Return JSON-compatible report data."""
    result = asdict(report)
    result["path"] = str(report.path)
    return result


def result_report_to_json(report: TestResultReport) -> str:
    """Serialize a test result report as stable, indented JSON."""
    return json.dumps(result_report_to_dict(report), indent=2, sort_keys=True)
