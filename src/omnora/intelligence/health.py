"""Explainable project health summaries built from local analysis signals."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from omnora.intelligence.duplicates import find_duplicate_python_code
from omnora.intelligence.inspector import inspect_project
from omnora.intelligence.maintainability import analyze_python_project


@dataclass(frozen=True, slots=True)
class HealthRecommendation:
    """A prioritized, evidence-backed suggestion for a project maintainer."""

    priority: str
    category: str
    title: str
    evidence: str
    action: str


@dataclass(frozen=True, slots=True)
class ProjectHealthReport:
    """Combined inventory and Python intelligence results for one project."""

    root: Path
    source_files: int
    total_lines: int
    todo_markers: int
    python_files: int
    python_functions: int
    python_classes: int
    duplicate_groups: int
    skipped_files: int
    syntax_errors: int
    recommendations: tuple[HealthRecommendation, ...]


def analyze_project_health(
    root: Path | str,
    *,
    max_files: int = 5000,
    max_file_bytes: int = 1_000_000,
) -> ProjectHealthReport:
    """Build a read-only project summary from existing bounded analysis modules.

    The report deliberately avoids a single quality score: its signals are
    explainable observations, not a definitive measure of engineering quality.
    """
    inventory = inspect_project(
        root, max_files=max_files, max_file_bytes=max_file_bytes
    )
    maintainability = analyze_python_project(
        root, max_files=max_files, max_file_bytes=max_file_bytes
    )
    duplicates = find_duplicate_python_code(
        root, max_files=max_files, max_file_bytes=max_file_bytes
    )

    recommendations: list[HealthRecommendation] = []

    for finding in maintainability.findings:
        recommendations.append(
            HealthRecommendation(
                priority="review",
                category="maintainability",
                title=f"Review {finding.subject}",
                evidence=f"{finding.path}:{finding.line} — {finding.message}",
                action=finding.recommendation,
            )
        )

    for index, group in enumerate(duplicates.groups, start=1):
        locations = ", ".join(
            f"{item.path}:{item.line}" for item in group.locations[:5]
        )
        if len(group.locations) > 5:
            locations += f", and {len(group.locations) - 5} more"
        recommendations.append(
            HealthRecommendation(
                priority="review",
                category="duplication",
                title=f"Review structural similarity group {index}",
                evidence=f"{len(group.locations)} functions share a syntax shape: {locations}.",
                action="Compare behavior and requirements before deciding whether to consolidate.",
            )
        )

    if inventory.todo_markers:
        recommendations.append(
            HealthRecommendation(
                priority="informational",
                category="work tracking",
                title="Review TODO and FIXME markers",
                evidence=f"Found {inventory.todo_markers} TODO/FIXME markers in inspected source files.",
                action="Confirm each marker is still relevant and has an owner or tracking issue.",
            )
        )

    skipped = max(
        inventory.files_skipped,
        maintainability.files_skipped,
        duplicates.files_skipped,
    )
    syntax_errors = max(maintainability.syntax_errors, duplicates.syntax_errors)
    if skipped:
        recommendations.append(
            HealthRecommendation(
                priority="informational",
                category="coverage",
                title="Check analysis coverage",
                evidence=f"{skipped} files were skipped by limits, exclusions, or read errors.",
                action="Review the configured limits and skipped-file causes before interpreting this report.",
            )
        )
    if syntax_errors:
        recommendations.append(
            HealthRecommendation(
                priority="review",
                category="Python parsing",
                title="Review Python syntax errors",
                evidence=f"{syntax_errors} Python file parse attempts failed.",
                action="Check the affected files; syntax errors prevent Python intelligence analysis.",
            )
        )

    priority_order = {"review": 0, "informational": 1}
    recommendations.sort(
        key=lambda item: (
            priority_order.get(item.priority, 2),
            item.category,
            item.title,
            item.evidence,
        )
    )

    return ProjectHealthReport(
        root=inventory.root,
        source_files=inventory.files_analyzed,
        total_lines=inventory.lines_total,
        todo_markers=inventory.todo_markers,
        python_files=maintainability.files_analyzed,
        python_functions=maintainability.functions,
        python_classes=maintainability.classes,
        duplicate_groups=len(duplicates.groups),
        skipped_files=skipped,
        syntax_errors=syntax_errors,
        recommendations=tuple(recommendations),
    )
