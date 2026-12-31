"""Combined, explainable project health reporting built from local Python signals."""

from __future__ import annotations

import re
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Literal

from omnora.intelligence._bounded_files import MAX_TOTAL_BYTES
from omnora.intelligence.duplicates import find_duplicate_python_code
from omnora.intelligence.inspector import inspect_project
from omnora.intelligence.maintainability import analyze_python_project
from omnora.intelligence.patterns import analyze_python_patterns

Severity = Literal["review", "info", "incomplete"]


@dataclass(frozen=True, slots=True)
class HealthFinding:
    """One explainable observation with a practical next step."""

    category: str
    severity: Severity
    title: str
    detail: str
    recommendation: str
    locations: tuple[str, ...] = ()


@dataclass(frozen=True, slots=True)
class ProjectHealthReport:
    """Combined project inventory and Python intelligence summary."""

    root: Path
    source_files: int
    python_files: int
    classes: int
    functions: int
    todo_markers: int
    duplicate_groups: int
    pattern_findings: int
    patterns_truncated: bool
    files_skipped: int
    syntax_errors: int
    findings: tuple[HealthFinding, ...]


def build_project_health_report(
    root: Path | str,
    *,
    max_files: int = 5_000,
    max_file_bytes: int = 1_000_000,
    max_total_bytes: int = MAX_TOTAL_BYTES,
) -> ProjectHealthReport:
    """Build a local-only report from the existing bounded analysis engines.

    The report deliberately does not invent a single quality score. Every
    observation is traceable to a metric or source location and needs human
    judgement before it becomes engineering work.
    """
    project = Path(root).expanduser()
    inventory = inspect_project(
        project,
        max_files=max_files,
        max_file_bytes=max_file_bytes,
        max_total_bytes=max_total_bytes,
    )
    maintainability = analyze_python_project(
        project,
        max_files=max_files,
        max_file_bytes=max_file_bytes,
        max_total_bytes=max_total_bytes,
    )
    duplicates = find_duplicate_python_code(
        project,
        max_files=max_files,
        max_file_bytes=max_file_bytes,
        max_total_bytes=max_total_bytes,
    )
    patterns = analyze_python_patterns(
        project,
        max_files=max_files,
        max_file_bytes=max_file_bytes,
        max_total_bytes=max_total_bytes,
    )

    findings: list[HealthFinding] = []

    for item in maintainability.findings:
        findings.append(
            HealthFinding(
                category="maintainability",
                severity="review",
                title=f"Review function: {item.subject}",
                detail=f"{item.path}:{item.line} — {item.message}",
                recommendation=item.recommendation,
                locations=(f"{item.path}:{item.line}",),
            )
        )

    for group in duplicates.groups:
        locations = tuple(
            f"{item.path}:{item.line} ({item.function})"
            for item in group.locations
        )
        findings.append(
            HealthFinding(
                category="duplication",
                severity="review",
                title="Review structurally similar functions",
                detail=(
                    f"{len(group.locations)} functions share a normalized "
                    f"syntax shape ({group.node_count} AST nodes)."
                ),
                recommendation=(
                    "Compare behavior and tests; extract shared logic only "
                    "if the functions have the same responsibility."
                ),
                locations=locations,
            )
        )

    for pattern_finding in patterns.findings:
        findings.append(
            HealthFinding(
                category="python-patterns",
                severity="info" if pattern_finding.severity == "info" else "review",
                title=(
                    f"Review {pattern_finding.rule_id}: "
                    f"{pattern_finding.path}:{pattern_finding.line}"
                ),
                detail=(
                    f"{pattern_finding.path}:{pattern_finding.line} — "
                    f"{pattern_finding.message}"
                ),
                recommendation=pattern_finding.recommendation,
                locations=(
                    f"{pattern_finding.path}:{pattern_finding.line}",
                ),
            )
        )

    if inventory.todo_markers:
        findings.append(
            HealthFinding(
                category="work-items",
                severity="info",
                title="TODO/FIXME markers found",
                detail=f"Found {inventory.todo_markers} TODO/FIXME markers.",
                recommendation=(
                    "Review each marker and convert valid work into a tracked "
                    "issue or remove stale comments."
                ),
            )
        )

    skipped = max(
        inventory.files_skipped,
        maintainability.files_skipped,
        duplicates.files_skipped,
        patterns.files_skipped,
    )
    syntax_errors = max(
        maintainability.syntax_errors,
        duplicates.syntax_errors,
        patterns.syntax_errors,
    )
    if skipped or syntax_errors or patterns.findings_truncated:
        findings.append(
            HealthFinding(
                category="analysis-coverage",
                severity="incomplete",
                title="Some files were not fully analyzed",
                detail=(
                    f"{skipped} file(s) skipped and {syntax_errors} Python "
                    "syntax error(s) encountered by Python analyzers. "
                    f"Pattern findings capped: {patterns.findings_truncated}."
                ),
                recommendation=(
                    "Review skipped-file limits and syntax errors before "
                    "treating this report as complete."
                ),
            )
        )

    findings.sort(
        key=lambda item: (
            {"incomplete": 0, "review": 1, "info": 2}[item.severity],
            item.category,
            item.title,
            item.locations,
        )
    )

    return ProjectHealthReport(
        root=inventory.root,
        source_files=inventory.files_analyzed,
        python_files=maintainability.files_analyzed,
        classes=maintainability.classes,
        functions=maintainability.functions,
        todo_markers=inventory.todo_markers,
        duplicate_groups=len(duplicates.groups),
        pattern_findings=len(patterns.findings),
        patterns_truncated=patterns.findings_truncated,
        files_skipped=skipped,
        syntax_errors=syntax_errors,
        findings=tuple(findings),
    )


def project_health_to_dict(report: ProjectHealthReport) -> dict[str, object]:
    """Convert a report into JSON-compatible plain Python values."""
    result = asdict(report)
    result["root"] = str(report.root)
    return result



def project_health_to_sarif(report: ProjectHealthReport) -> dict[str, object]:
    """Convert health findings to a SARIF 2.1.0 document for code-scanning tools."""
    from omnora import __version__

    rule_findings: dict[str, HealthFinding] = {}
    results: list[dict[str, object]] = []
    for finding in report.findings:
        rule_id = f"OMNORA/{finding.category}"
        rule_findings.setdefault(rule_id, finding)
        level = "note" if finding.severity == "info" else "warning"
        result: dict[str, object] = {
            "ruleId": rule_id,
            "level": level,
            "message": {"text": finding.detail},
            "properties": {
                "severity": finding.severity,
                "recommendation": finding.recommendation,
            },
        }
        locations: list[dict[str, object]] = []
        for location in finding.locations:
            match = re.match(r"^(.*?):(\d+)(?:\s|$)", location)
            if match:
                uri = match.group(1).replace("\\", "/")
                locations.append(
                    {
                        "physicalLocation": {
                            "artifactLocation": {"uri": uri},
                            "region": {"startLine": int(match.group(2))},
                        }
                    }
                )
        if locations:
            result["locations"] = locations
        results.append(result)

    rule_ids = sorted(rule_findings)
    rules = [
        {
            "id": rule_id,
            "shortDescription": {"text": rule_findings[rule_id].title},
            "help": {"text": rule_findings[rule_id].recommendation},
            "defaultConfiguration": {"level": "warning"},
        }
        for rule_id in rule_ids
    ]
    rule_indexes = {rule_id: index for index, rule_id in enumerate(rule_ids)}
    for result in results:
        result["ruleIndex"] = rule_indexes[str(result["ruleId"])]

    return {
        "$schema": (
            "https://raw.githubusercontent.com/oasis-tcs/sarif-spec/"
            "master/Schemata/sarif-schema-2.1.0.json"
        ),
        "version": "2.1.0",
        "runs": [
            {
                "tool": {
                    "driver": {
                        "name": "OMNORA",
                        "version": __version__,
                        "rules": rules,
                    }
                },
                "results": results,
                "properties": {
                    "projectRoot": str(report.root),
                    "sourceFiles": report.source_files,
                    "pythonFiles": report.python_files,
                    "filesSkipped": report.files_skipped,
                    "syntaxErrors": report.syntax_errors,
                },
            }
        ],
    }
