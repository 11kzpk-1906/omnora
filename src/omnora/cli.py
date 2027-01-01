"""Command-line interface for OMNORA."""

from __future__ import annotations

import json
import sqlite3
from pathlib import Path

import typer
from rich.console import Console
from rich.markup import escape
from rich.table import Table

from omnora import __version__
from omnora.core.config import get_config_dir, load_config
from omnora.core.database import Database
from omnora.core.diagnostics import run_diagnostics
from omnora.core.logging import configure_logging
from omnora.intelligence.dependencies import analyze_python_imports
from omnora.intelligence.duplicates import find_duplicate_python_code
from omnora.intelligence.explain import OllamaExplainer
from omnora.intelligence.health import (
    build_project_health_report,
    project_health_to_dict,
    project_health_to_sarif,
)
from omnora.intelligence.inspector import inspect_project
from omnora.intelligence.maintainability import analyze_python_project
from omnora.intelligence.patterns import analyze_python_patterns, pattern_report_to_dict
from omnora.intelligence.risk import assess_project_risk, risk_report_to_dict
from omnora.intelligence.test_discovery import discover_python_tests
from omnora.intelligence.test_results import parse_junit_report, result_report_to_dict
from omnora.intelligence.tool_reports import (
    coverage_report_to_dict,
    parse_coverage_xml_report,
    parse_ruff_json_report,
    ruff_report_to_dict,
)
from omnora.intelligence.workflow import build_workflow_plan, workflow_plan_to_dict

app = typer.Typer(
    name="omnora",
    help="Local-first engineering productivity toolkit.",
    no_args_is_help=True,
    add_completion=True,
)
console = Console()

_INIT_FIRST_MESSAGE = (
    "[yellow]Run 'omnora init' to initialize or upgrade project registration first.[/yellow]"
)


@app.callback()
def setup() -> None:
    """Initialize CLI defaults without creating files or contacting a network."""
    config = load_config()
    configure_logging(config.log_level)


@app.command()
def version() -> None:
    """Show the installed OMNORA version."""
    console.print(f"OMNORA [bold cyan]v{__version__}[/bold cyan]")


@app.command()
def doctor() -> None:
    """Run explainable local environment checks."""
    table = Table(title="OMNORA environment diagnostics")
    table.add_column("Check", style="cyan")
    table.add_column("Status")
    table.add_column("Details")

    for result in run_diagnostics():
        style = "green" if result.status == "ok" else "yellow"
        table.add_row(result.name, f"[{style}]{result.status}[/{style}]", result.details)

    console.print(table)
    console.print("[green]Local diagnostics completed. No network requests were made.[/green]")


@app.command("config-path")
def config_path() -> None:
    """Show the per-user configuration directory."""
    console.print(str(get_config_dir()))


@app.command()
def init() -> None:
    """Create OMNORA's local data store (an explicit, local-only action)."""
    config = load_config()
    database = Database(config.database_path)
    database.initialize()
    console.print(f"[green]Initialized local database:[/green] {database.path}")


@app.command("register-project")
def register_project(
    path: Path = typer.Argument(..., exists=True, file_okay=False, dir_okay=True, readable=True),
    name: str | None = typer.Option(None, "--name", help="Optional display name for the project."),
) -> None:
    """Register an existing project directory in OMNORA's local database."""
    database = Database(load_config().database_path)
    if database.schema_version() < 3:
        console.print(_INIT_FIRST_MESSAGE)
        raise typer.Exit(code=1)
    try:
        project = database.register_project(path, name=name)
    except (OSError, ValueError, RuntimeError) as exc:
        console.print(f"[red]Project registration failed:[/red] {exc}")
        raise typer.Exit(code=1) from exc
    console.print(
        f"[green]Registered project #{project.project_id}:[/green] "
        f"{project.name} · {project.project_path}"
    )


@app.command("list-projects")
def list_projects() -> None:
    """List projects registered in OMNORA's local database."""
    database = Database(load_config().database_path)
    if database.schema_version() < 3:
        console.print(_INIT_FIRST_MESSAGE)
        raise typer.Exit(code=1)
    try:
        projects = database.list_registered_projects()
    except (OSError, RuntimeError) as exc:
        console.print(f"[red]Project listing failed:[/red] {exc}")
        raise typer.Exit(code=1) from exc
    if not projects:
        console.print("[yellow]No projects registered yet.[/yellow]")
        return
    table = Table(title="OMNORA registered projects")
    table.add_column("ID", justify="right")
    table.add_column("Name")
    table.add_column("Path")
    for project in projects:
        table.add_row(str(project.project_id), project.name, project.project_path)
    console.print(table)


@app.command("unregister-project")
def unregister_project(
    project_id: int = typer.Argument(..., min=1),
) -> None:
    """Remove a project's registration metadata without deleting its files."""
    database = Database(load_config().database_path)
    if database.schema_version() < 3:
        console.print(_INIT_FIRST_MESSAGE)
        raise typer.Exit(code=1)
    try:
        removed = database.remove_registered_project(project_id)
    except (OSError, ValueError, RuntimeError) as exc:
        console.print(f"[red]Project unregistration failed:[/red] {exc}")
        raise typer.Exit(code=1) from exc
    if removed:
        console.print(f"[green]Removed registration for project #{project_id}.[/green]")
    else:
        console.print(f"[yellow]No registered project found with ID #{project_id}.[/yellow]")


@app.command()
def inspect(
    path: Path = typer.Argument(..., exists=True, file_okay=False, dir_okay=True, readable=True),
) -> None:
    """Summarize source files in an explicitly supplied project directory."""
    try:
        report = inspect_project(path)
    except (OSError, ValueError) as exc:
        console.print(f"[red]Inspection failed:[/red] {exc}")
        raise typer.Exit(code=1) from exc

    table = Table(title="OMNORA source inspection")
    table.add_column("Metric", style="cyan")
    table.add_column("Result", justify="right")
    table.add_row("Project", str(report.root))
    table.add_row("Source files analyzed", str(report.files_analyzed))
    table.add_row("Lines", str(report.lines_total))
    table.add_row("Blank lines", str(report.blank_lines))
    table.add_row("TODO / FIXME markers", str(report.todo_markers))
    table.add_row("Files skipped by safety limits or read errors", str(report.files_skipped))
    console.print(table)

    if report.extension_counts:
        extensions = Table(title="Files by language extension")
        extensions.add_column("Extension")
        extensions.add_column("Files", justify="right")
        for extension, count in report.extension_counts:
            extensions.add_row(extension, str(count))
        console.print(extensions)

    console.print(
        "[green]Read-only inspection complete. No files were changed or uploaded.[/green]"
    )


@app.command("analyze-python")
def analyze_python(
    path: Path = typer.Argument(..., exists=True, file_okay=False, dir_okay=True, readable=True),
) -> None:
    """Report explainable maintainability signals in Python source files."""
    try:
        report = analyze_python_project(path)
    except (OSError, ValueError) as exc:
        console.print(f"[red]Analysis failed:[/red] {exc}")
        raise typer.Exit(code=1) from exc

    table = Table(title="OMNORA Python maintainability analysis")
    table.add_column("Metric", style="cyan")
    table.add_column("Result", justify="right")
    table.add_row("Python files analyzed", str(report.files_analyzed))
    table.add_row("Files skipped", str(report.files_skipped))
    table.add_row("Syntax errors", str(report.syntax_errors))
    table.add_row("Classes", str(report.classes))
    table.add_row("Functions", str(report.functions))
    table.add_row("Findings", str(len(report.findings)))
    console.print(table)

    if report.findings:
        findings = Table(title="Explainable findings")
        findings.add_column("Location")
        findings.add_column("Observation")
        findings.add_column("Recommendation")
        for finding in report.findings:
            findings.add_row(
                f"{finding.path}:{finding.line} ({finding.subject})",
                finding.message,
                finding.recommendation,
            )
        console.print(findings)
    console.print("[green]Read-only analysis complete. No files were changed or uploaded.[/green]")


@app.command("find-duplicates")
def find_duplicates(
    path: Path = typer.Argument(..., exists=True, file_okay=False, dir_okay=True, readable=True),
) -> None:
    """Find structurally similar Python function bodies in a chosen directory."""
    try:
        report = find_duplicate_python_code(path)
    except (OSError, ValueError) as exc:
        console.print(f"[red]Duplicate analysis failed:[/red] {exc}")
        raise typer.Exit(code=1) from exc

    summary = Table(title="OMNORA Python duplicate-code analysis")
    summary.add_column("Metric", style="cyan")
    summary.add_column("Result", justify="right")
    summary.add_row("Python files analyzed", str(report.files_analyzed))
    summary.add_row("Files skipped", str(report.files_skipped))
    summary.add_row("Syntax errors", str(report.syntax_errors))
    summary.add_row("Functions considered", str(report.functions_considered))
    summary.add_row("Candidate groups", str(len(report.groups)))
    console.print(summary)

    if report.groups:
        findings = Table(title="Structural similarity candidates")
        findings.add_column("Group")
        findings.add_column("AST nodes", justify="right")
        findings.add_column("Locations")
        for index, group in enumerate(report.groups, start=1):
            locations = "\n".join(
                f"{item.path}:{item.line} ({item.function})" for item in group.locations
            )
            findings.add_row(f"{index} · {group.fingerprint}", str(group.node_count), locations)
        console.print(findings)
        console.print(
            "[yellow]Candidates share normalized syntax structure; review them manually. "
            "They are not proof of identical behavior.[/yellow]"
        )
    else:
        console.print("[green]No structural duplicate candidates found.[/green]")
    console.print("[green]Read-only analysis complete. No files were changed or uploaded.[/green]")


@app.command()
def health(
    path: Path = typer.Argument(..., exists=True, file_okay=False, dir_okay=True, readable=True),
    output_format: str = typer.Option(
        "text", "--format", help="Output format: text, json, or sarif."
    ),
) -> None:
    """Build a combined, explainable health report for a chosen project directory."""
    selected_format = output_format.lower()
    if selected_format not in {"text", "json", "sarif"}:
        raise typer.BadParameter("Choose 'text', 'json', or 'sarif'.")

    try:
        report = build_project_health_report(path)
    except (OSError, ValueError) as exc:
        console.print(f"[red]Health report failed:[/red] {exc}")
        raise typer.Exit(code=1) from exc

    if selected_format == "json":
        console.print(json.dumps(project_health_to_dict(report), indent=2), markup=False)
        return
    if selected_format == "sarif":
        console.print(json.dumps(project_health_to_sarif(report), indent=2), markup=False)
        return

    summary = Table(title="OMNORA project health report")
    summary.add_column("Metric", style="cyan")
    summary.add_column("Result", justify="right")
    summary.add_row("Project", str(report.root))
    summary.add_row("Source files", str(report.source_files))
    summary.add_row("Python files", str(report.python_files))
    summary.add_row("Classes / functions", f"{report.classes} / {report.functions}")
    summary.add_row("TODO / FIXME markers", str(report.todo_markers))
    summary.add_row("Duplicate candidate groups", str(report.duplicate_groups))
    summary.add_row("Python pattern findings", str(report.pattern_findings))
    summary.add_row("Files skipped", str(report.files_skipped))
    summary.add_row("Syntax errors", str(report.syntax_errors))
    summary.add_row("Findings", str(len(report.findings)))
    console.print(summary)

    if report.findings:
        findings = Table(title="Prioritized observations (review before acting)")
        findings.add_column("Priority")
        findings.add_column("Category")
        findings.add_column("Observation")
        findings.add_column("Next step")
        for finding in report.findings:
            findings.add_row(
                finding.severity.upper(),
                finding.category,
                finding.detail,
                finding.recommendation,
            )
        console.print(findings)
    else:
        console.print(
            "[green]No reportable signals found within the configured analysis limits.[/green]"
        )
    console.print("[green]Read-only report complete. No files were changed or uploaded.[/green]")


@app.command("discover-tests")
def discover_tests(
    path: Path = typer.Argument(..., exists=True, file_okay=False, dir_okay=True, readable=True),
) -> None:
    """Discover Python test files and definitions without importing or running them."""
    try:
        report = discover_python_tests(path)
    except (OSError, ValueError) as exc:
        console.print(f"[red]Test discovery failed:[/red] {exc}")
        raise typer.Exit(code=1) from exc

    summary = Table(title="OMNORA static Python test discovery")
    summary.add_column("Metric", style="cyan")
    summary.add_column("Result", justify="right")
    summary.add_row("Project", str(report.root))
    summary.add_row("Python files examined", str(report.files_examined))
    summary.add_row("Test files", str(report.test_files))
    summary.add_row("Test functions / methods", str(report.test_functions))
    summary.add_row("Test classes", str(report.test_classes))
    summary.add_row("Files skipped", str(report.files_skipped))
    summary.add_row("Syntax errors", str(report.syntax_errors))
    console.print(summary)

    if report.files:
        details = Table(title="Discovered test files")
        details.add_column("File")
        details.add_column("Functions", justify="right")
        details.add_column("Classes", justify="right")
        for item in report.files:
            details.add_row(str(item.path), str(item.test_functions), str(item.test_classes))
        console.print(details)
    console.print(
        "[green]Static discovery complete. No modules were imported and no tests were run.[/green]"
    )


@app.command("test-results")
def test_results(
    path: Path = typer.Argument(..., exists=True, file_okay=True, dir_okay=False, readable=True),
    output_format: str = typer.Option(
        "text", "--format", help="Output format: text or json."
    ),
) -> None:
    """Summarize a local JUnit XML report without running its tests."""
    selected_format = output_format.lower()
    if selected_format not in {"text", "json"}:
        raise typer.BadParameter("Choose either 'text' or 'json'.")

    try:
        report = parse_junit_report(path)
    except (OSError, ValueError) as exc:
        console.print(f"[red]Test report parsing failed:[/red] {exc}")
        raise typer.Exit(code=1) from exc

    if selected_format == "json":
        console.print(json.dumps(result_report_to_dict(report), indent=2), markup=False)
        return

    summary = Table(title="OMNORA JUnit test results")
    summary.add_column("Outcome", style="cyan")
    summary.add_column("Count", justify="right")
    summary.add_row("Total test cases", str(report.test_cases))
    summary.add_row("Passed", str(report.passed))
    summary.add_row("Failures", str(report.failures))
    summary.add_row("Errors", str(report.errors))
    summary.add_row("Skipped", str(report.skipped))
    summary.add_row("Duration (seconds)", f"{report.duration_seconds:.3f}")
    console.print(summary)
    console.print("[green]Local report parsed. No tests were executed.[/green]")


@app.command("dependency-graph")
def dependency_graph(
    path: Path = typer.Argument(..., exists=True, file_okay=False, dir_okay=True, readable=True),
    output_format: str = typer.Option(
        "text", "--format", help="Output format: text or json."
    ),
) -> None:
    """Analyze local Python imports, module coupling, and dependency cycles."""
    selected_format = output_format.lower()
    if selected_format not in {"text", "json"}:
        raise typer.BadParameter("Choose either 'text' or 'json'.")

    try:
        report = analyze_python_imports(path)
    except (OSError, ValueError) as exc:
        console.print(f"[red]Dependency analysis failed:[/red] {exc}")
        raise typer.Exit(code=1) from exc

    if selected_format == "json":
        payload = {
            "root": str(report.root),
            "modules_analyzed": report.modules_analyzed,
            "edges": report.edges,
            "files_skipped": report.files_skipped,
            "syntax_errors": report.syntax_errors,
            "external_imports": report.external_imports,
            "modules": [
                {
                    "name": item.name,
                    "path": str(item.path),
                    "dependencies": list(item.dependencies),
                    "dependents": list(item.dependents),
                }
                for item in report.modules
            ],
            "cycles": [list(item.modules) for item in report.cycles],
        }
        console.print(json.dumps(payload, indent=2), markup=False)
        return

    summary = Table(title="OMNORA Python dependency graph")
    summary.add_column("Metric", style="cyan")
    summary.add_column("Result", justify="right")
    summary.add_row("Modules analyzed", str(report.modules_analyzed))
    summary.add_row("Local dependency edges", str(report.edges))
    summary.add_row("External/unresolved imports", str(report.external_imports))
    summary.add_row("Files skipped", str(report.files_skipped))
    summary.add_row("Syntax errors", str(report.syntax_errors))
    summary.add_row("Dependency cycles", str(len(report.cycles)))
    console.print(summary)

    if report.modules:
        details = Table(title="Module coupling")
        details.add_column("Module")
        details.add_column("Imports", justify="right")
        details.add_column("Imported by", justify="right")
        details.add_column("Dependencies")
        for item in report.modules:
            details.add_row(
                item.name,
                str(len(item.dependencies)),
                str(len(item.dependents)),
                ", ".join(item.dependencies) or "—",
            )
        console.print(details)

    if report.cycles:
        cycle_table = Table(title="Import cycles to review")
        cycle_table.add_column("Modules")
        for cycle in report.cycles:
            cycle_table.add_row(" → ".join(cycle.modules))
        console.print(cycle_table)
    else:
        console.print("[green]No local import cycles detected.[/green]")
    console.print(
        "[green]Static analysis complete. Modules were not imported or executed.[/green]"
    )


@app.command("review-patterns")
def review_patterns(
    path: Path = typer.Argument(..., exists=True, file_okay=False, dir_okay=True, readable=True),
    output_format: str = typer.Option(
        "text", "--format", help="Output format: text or json."
    ),
) -> None:
    """Review conservative bug-prone patterns in Python source files."""
    selected_format = output_format.lower()
    if selected_format not in {"text", "json"}:
        raise typer.BadParameter("Choose either 'text' or 'json'.")

    try:
        report = analyze_python_patterns(path)
    except (OSError, ValueError) as exc:
        console.print(f"[red]Pattern analysis failed:[/red] {exc}")
        raise typer.Exit(code=1) from exc

    if selected_format == "json":
        console.print(json.dumps(pattern_report_to_dict(report), indent=2), markup=False)
        return

    summary = Table(title="OMNORA Python pattern review")
    summary.add_column("Metric", style="cyan")
    summary.add_column("Result", justify="right")
    summary.add_row("Python files analyzed", str(report.files_analyzed))
    summary.add_row("Files skipped", str(report.files_skipped))
    summary.add_row("Syntax errors", str(report.syntax_errors))
    summary.add_row("Findings", str(len(report.findings)))
    summary.add_row("Findings truncated", str(report.findings_truncated))
    console.print(summary)

    if report.findings:
        details = Table(title="Review candidates (not automatic defect verdicts)")
        details.add_column("Rule")
        details.add_column("Severity")
        details.add_column("Location")
        details.add_column("Observation")
        details.add_column("Recommendation")
        for item in report.findings:
            details.add_row(
                item.rule_id,
                item.severity,
                f"{item.path}:{item.line}",
                item.message,
                item.recommendation,
            )
        console.print(details)
    else:
        console.print("[green]No configured Python patterns were found.[/green]")
    console.print("[green]Static analysis complete. No modules were imported or executed.[/green]")


@app.command("assess-risk")
def assess_risk(
    path: Path = typer.Argument(..., exists=True, file_okay=False, dir_okay=True, readable=True),
    output_format: str = typer.Option(
        "text", "--format", help="Output format: text or json."
    ),
) -> None:
    """Assess explainable project risk signals without executing project code."""
    selected_format = output_format.lower()
    if selected_format not in {"text", "json"}:
        raise typer.BadParameter("Choose either 'text' or 'json'.")

    try:
        report = assess_project_risk(path)
    except (OSError, ValueError) as exc:
        console.print(f"[red]Risk assessment failed:[/red] {exc}")
        raise typer.Exit(code=1) from exc

    if selected_format == "json":
        console.print(json.dumps(risk_report_to_dict(report), indent=2), markup=False)
        return

    summary = Table(title="OMNORA project risk assessment")
    summary.add_column("Metric", style="cyan")
    summary.add_column("Result", justify="right")
    summary.add_row("Risk score (advisory)", f"{report.risk_score}/100")
    summary.add_row("Risk level", report.risk_level)
    summary.add_row("High-severity findings", str(report.high))
    summary.add_row("Medium-severity findings", str(report.medium))
    summary.add_row("Low-severity findings", str(report.low))
    summary.add_row("Informational findings", str(report.info))
    summary.add_row("Files skipped", str(report.files_skipped))
    summary.add_row("Syntax errors", str(report.syntax_errors))
    summary.add_row("Findings truncated", str(report.findings_truncated))
    console.print(summary)

    categories = Table(title="Risk by category")
    categories.add_column("Category")
    categories.add_column("Findings", justify="right")
    categories.add_column("Points", justify="right")
    for category in report.categories:
        categories.add_row(
            category.category, str(category.findings), str(category.score_points)
        )
    console.print(categories)

    if report.findings:
        details = Table(title="Risk findings (advisory, not proof of defects)")
        details.add_column("Severity")
        details.add_column("Rule")
        details.add_column("Title")
        details.add_column("Evidence")
        details.add_column("Recommendation")
        for finding in report.findings:
            details.add_row(
                finding.severity,
                finding.rule_id,
                finding.title,
                finding.detail,
                finding.recommendation,
            )
        console.print(details)
    else:
        console.print("[green]No configured risk signals were detected.[/green]")
    console.print(
        "[dim]Risk score is an advisory review priority (high=25, medium=10, low=3, "
        "capped at 100), not proof of safety.[/dim]"
    )
    console.print(
        "[green]Static analysis complete. No modules were imported or executed.[/green]"
    )


@app.command()
def snapshot(
    path: Path = typer.Argument(..., exists=True, file_okay=False, dir_okay=True, readable=True),
) -> None:
    """Save a local project-health snapshot to OMNORA's SQLite history."""
    config = load_config()
    database = Database(config.database_path)
    if database.schema_version() < 2:
        console.print(
            "[yellow]Run 'omnora init' to initialize or upgrade local history first.[/yellow]"
        )
        raise typer.Exit(code=1)
    try:
        report = build_project_health_report(path)
        report_json = json.dumps(project_health_to_dict(report), sort_keys=True)
        snapshot_id = database.save_project_snapshot(report.root, report_json)
    except (OSError, ValueError, RuntimeError) as exc:
        console.print(f"[red]Snapshot failed:[/red] {exc}")
        raise typer.Exit(code=1) from exc
    console.print(
        f"[green]Saved project snapshot #{snapshot_id} for {report.root}.[/green]"
    )


@app.command()
def history(
    path: Path = typer.Argument(..., exists=True, file_okay=False, dir_okay=True, readable=True),
    limit: int = typer.Option(10, min=1, max=1_000, help="Number of recent snapshots to show."),
) -> None:
    """Review local project-health snapshots and compare the two latest reports."""
    config = load_config()
    database = Database(config.database_path)
    if database.schema_version() < 2:
        console.print(
            "[yellow]Run 'omnora init' to initialize or upgrade local history first.[/yellow]"
        )
        raise typer.Exit(code=1)
    try:
        snapshots = database.list_project_snapshots(path, limit=limit)
    except (OSError, ValueError, RuntimeError) as exc:
        console.print(f"[red]History lookup failed:[/red] {exc}")
        raise typer.Exit(code=1) from exc

    if not snapshots:
        console.print("[yellow]No snapshots found. Run 'omnora snapshot <project>'.[/yellow]")
        return

    def metrics(report_json: str) -> dict[str, int]:
        data = json.loads(report_json)
        return {
            "source_files": int(data.get("source_files", 0)),
            "python_files": int(data.get("python_files", 0)),
            "findings": len(data.get("findings", [])),
            "duplicate_groups": int(data.get("duplicate_groups", 0)),
            "pattern_findings": int(data.get("pattern_findings", 0)),
        }

    table = Table(title=f"OMNORA local history · {snapshots[0].project_path}")
    table.add_column("Snapshot")
    table.add_column("Created (UTC)")
    table.add_column("Source files", justify="right")
    table.add_column("Python files", justify="right")
    table.add_column("Findings", justify="right")
    table.add_column("Duplicate groups", justify="right")
    table.add_column("Pattern findings", justify="right")
    for item in reversed(snapshots):
        values = metrics(item.report_json)
        table.add_row(
            str(item.snapshot_id),
            item.created_at,
            str(values["source_files"]),
            str(values["python_files"]),
            str(values["findings"]),
            str(values["duplicate_groups"]),
            str(values["pattern_findings"]),
        )
    console.print(table)

    if len(snapshots) >= 2:
        latest = metrics(snapshots[0].report_json)
        previous = metrics(snapshots[1].report_json)
        changes = Table(title="Change since previous snapshot")
        changes.add_column("Metric")
        changes.add_column("Change", justify="right")
        for key, label in (
            ("findings", "Total findings"),
            ("duplicate_groups", "Duplicate candidate groups"),
            ("pattern_findings", "Python pattern findings"),
        ):
            delta = latest[key] - previous[key]
            changes.add_row(label, f"{delta:+d}")
        console.print(changes)
        console.print("[dim]Changes are raw metric differences, not a quality score.[/dim]")
    else:
        console.print("[dim]Save another snapshot to compare project trends.[/dim]")


@app.command()
def activity(
    limit: int = typer.Option(
        20,
        min=1,
        max=1_000,
        help="Number of recent local activity events to show.",
    ),
    event_type: str | None = typer.Option(
        None,
        "--type",
        help="Filter by an exact local activity event type.",
    ),
    output_format: str = typer.Option(
        "text", "--format", help="Output format: text or json."
    ),
) -> None:
    """Show recent local store activity such as snapshots and maintenance."""
    selected_format = output_format.lower()
    if selected_format not in {"text", "json"}:
        raise typer.BadParameter("Choose either 'text' or 'json'.")
    database = Database(load_config().database_path)
    try:
        events = database.list_activity_events(limit=limit, event_type=event_type)
    except (OSError, ValueError, RuntimeError, sqlite3.Error) as exc:
        console.print(f"[red]Activity lookup failed:[/red] {exc}")
        raise typer.Exit(code=1) from exc

    if selected_format == "json":
        payload = [
            {
                "id": item.event_id,
                "event_type": item.event_type,
                "created_at": item.created_at,
                "payload": item.payload,
            }
            for item in events
        ]
        console.print(json.dumps(payload, indent=2, sort_keys=True), markup=False)
        return

    if not events:
        console.print("[yellow]No local activity events found.[/yellow]")
        return

    table = Table(title="OMNORA local activity")
    table.add_column("ID", justify="right")
    table.add_column("Created (UTC)")
    table.add_column("Event type")
    table.add_column("Payload")
    for item in events:
        payload_text = json.dumps(item.payload, sort_keys=True, separators=(",", ":"))
        table.add_row(
            str(item.event_id),
            item.created_at,
            escape(item.event_type),
            escape(payload_text),
        )
    console.print(table)


@app.command()
def integrity(
    output_format: str = typer.Option(
        "text", "--format", help="Output format: text or json."
    ),
) -> None:
    """Check SQLite integrity and foreign-key consistency of the local store."""
    selected_format = output_format.lower()
    if selected_format not in {"text", "json"}:
        raise typer.BadParameter("Choose either 'text' or 'json'.")
    database = Database(load_config().database_path)
    try:
        report = database.integrity_check()
    except (OSError, RuntimeError, sqlite3.Error) as exc:
        console.print(f"[red]Integrity check failed:[/red] {exc}")
        raise typer.Exit(code=1) from exc

    if selected_format == "json":
        payload = {
            "ok": report.ok,
            "schema_version": report.schema_version,
            "messages": list(report.messages),
            "foreign_key_violations": report.foreign_key_violations,
            "size_bytes": report.size_bytes,
        }
        console.print(json.dumps(payload, indent=2, sort_keys=True), markup=False)
    else:
        style = "green" if report.ok else "red"
        status = "ok" if report.ok else "issues found"
        console.print(f"[{style}]Local store integrity: {status}[/{style}]")
        table = Table(title="OMNORA local store integrity")
        table.add_column("Check", style="cyan")
        table.add_column("Result")
        table.add_row("Schema version", str(report.schema_version))
        table.add_row("Size (bytes)", str(report.size_bytes))
        table.add_row("Foreign-key violations", str(report.foreign_key_violations))
        table.add_row("Messages", "; ".join(report.messages) or "none")
        console.print(table)
    if not report.ok:
        raise typer.Exit(code=1)


@app.command()
def backup(
    destination: Path = typer.Argument(..., help="Explicit local backup file destination."),
    overwrite: bool = typer.Option(
        False,
        "--overwrite",
        help="Replace an existing destination file.",
    ),
) -> None:
    """Create a verified local SQLite backup at an explicit destination."""
    database = Database(load_config().database_path)
    try:
        report = database.backup(destination, overwrite=overwrite)
    except (OSError, ValueError, RuntimeError, sqlite3.Error) as exc:
        console.print(f"[red]Backup failed:[/red] {exc}")
        raise typer.Exit(code=1) from exc
    console.print(f"[green]Backup written:[/green] {report.destination}")
    console.print(
        f"Size: {report.size_bytes} bytes; schema version: {report.schema_version}"
    )


@app.command("export-data")
def export_data(
    destination: Path = typer.Argument(..., help="Explicit local JSON export file destination."),
    overwrite: bool = typer.Option(
        False,
        "--overwrite",
        help="Replace an existing destination file.",
    ),
) -> None:
    """Export local registrations, snapshots, and activity to a bounded JSON file."""
    database = Database(load_config().database_path)
    try:
        report = database.export_data(destination, overwrite=overwrite)
    except (OSError, ValueError, RuntimeError, sqlite3.Error) as exc:
        console.print(f"[red]Export failed:[/red] {exc}")
        raise typer.Exit(code=1) from exc
    console.print(f"[green]Local data exported:[/green] {report.destination}")
    console.print(
        f"Registered projects: {report.registered_projects}; "
        f"snapshots: {report.project_snapshots}; "
        f"activity events: {report.activity_events}; "
        f"size: {report.size_bytes} bytes"
    )
    console.print(
        "[dim]Review exports before sharing: they contain local metadata and report JSON.[/dim]"
    )


@app.command("import-data")
def import_data(
    source: Path = typer.Argument(
        ...,
        exists=True,
        file_okay=True,
        dir_okay=False,
        readable=True,
        help="Explicit OMNORA JSON export file to merge.",
    ),
) -> None:
    """Merge a bounded OMNORA JSON export into the initialized local store."""
    database = Database(load_config().database_path)
    try:
        report = database.import_data(source)
    except (OSError, ValueError, RuntimeError, sqlite3.Error) as exc:
        console.print(f"[red]Import failed:[/red] {exc}")
        raise typer.Exit(code=1) from exc
    console.print(f"[green]Imported local data:[/green] {report.source}")
    console.print(
        "Registered projects: "
        f"{report.registered_projects_added} added, "
        f"{report.registered_projects_skipped} skipped"
    )
    console.print(
        "Snapshots: "
        f"{report.project_snapshots_added} added, "
        f"{report.project_snapshots_skipped} skipped"
    )
    console.print(
        "Activity events: "
        f"{report.activity_events_added} added, "
        f"{report.activity_events_skipped} skipped"
    )


@app.command()
def prune(
    keep_snapshots: int | None = typer.Option(
        None,
        "--keep-snapshots",
        min=1,
        max=100_000,
        help="Keep the newest N snapshots per project path.",
    ),
    keep_activity: int | None = typer.Option(
        None,
        "--keep-activity",
        min=0,
        max=100_000,
        help="Keep the newest N activity events overall.",
    ),
    older_than_days: int | None = typer.Option(
        None,
        "--older-than-days",
        min=1,
        max=36_500,
        help="Match snapshots and activity older than this many days.",
    ),
    apply: bool = typer.Option(
        False,
        "--apply",
        help="Delete matching records; without this flag only preview counts.",
    ),
    output_format: str = typer.Option(
        "text", "--format", help="Output format: text or json."
    ),
) -> None:
    """Preview or apply retention rules for local snapshots and activity."""
    selected_format = output_format.lower()
    if selected_format not in {"text", "json"}:
        raise typer.BadParameter("Choose either 'text' or 'json'.")
    database = Database(load_config().database_path)
    try:
        report = database.prune_history(
            keep_snapshots=keep_snapshots,
            keep_activity=keep_activity,
            older_than_days=older_than_days,
            dry_run=not apply,
        )
    except (OSError, ValueError, RuntimeError, sqlite3.Error) as exc:
        console.print(f"[red]Prune failed:[/red] {exc}")
        raise typer.Exit(code=1) from exc

    if selected_format == "json":
        payload = {
            "dry_run": report.dry_run,
            "cutoff": report.cutoff,
            "snapshots_removed": report.snapshots_removed,
            "snapshots_remaining": report.snapshots_remaining,
            "activity_events_removed": report.activity_events_removed,
            "activity_events_remaining": report.activity_events_remaining,
        }
        console.print(
            json.dumps(payload, indent=2, sort_keys=True),
            markup=False,
            soft_wrap=True,
        )
        return

    if report.dry_run:
        console.print("[yellow]Prune preview - no changes made.[/yellow]")
    else:
        console.print("[green]Local history pruned.[/green]")
    table = Table(title="OMNORA local store retention")
    table.add_column("Rule result", style="cyan")
    table.add_column("Value")
    table.add_row("Older-than cutoff", report.cutoff or "not set")
    table.add_row(
        "Snapshots",
        f"{report.snapshots_removed} removed, "
        f"{report.snapshots_remaining} remaining",
    )
    table.add_row(
        "Activity events",
        f"{report.activity_events_removed} removed, "
        f"{report.activity_events_remaining} remaining",
    )
    console.print(table)
    if report.dry_run:
        console.print("[dim]Re-run with --apply to delete matching records.[/dim]")


@app.command("restore-backup")
def restore_backup(
    source: Path = typer.Argument(
        ...,
        exists=True,
        file_okay=True,
        dir_okay=False,
        readable=True,
        help="Verified local SQLite backup to restore.",
    ),
    no_pre_restore_backup: bool = typer.Option(
        False,
        "--no-pre-restore-backup",
        help="Skip preserving the current local store before replacing it.",
    ),
    output_format: str = typer.Option(
        "text", "--format", help="Output format: text or json."
    ),
) -> None:
    """Restore the local store from a verified SQLite backup."""
    selected_format = output_format.lower()
    if selected_format not in {"text", "json"}:
        raise typer.BadParameter("Choose either 'text' or 'json'.")
    database = Database(load_config().database_path)
    try:
        report = database.restore_backup(
            source,
            pre_restore_backup=not no_pre_restore_backup,
        )
    except (OSError, ValueError, RuntimeError, sqlite3.Error) as exc:
        console.print(f"[red]Restore failed:[/red] {exc}")
        raise typer.Exit(code=1) from exc

    if selected_format == "json":
        payload = {
            "source": str(report.source),
            "destination": str(report.destination),
            "pre_restore_backup": (
                str(report.pre_restore_backup)
                if report.pre_restore_backup is not None
                else None
            ),
            "schema_version": report.schema_version,
            "size_bytes": report.size_bytes,
            "restored_at": report.restored_at,
        }
        console.print(
            json.dumps(payload, indent=2, sort_keys=True),
            markup=False,
            soft_wrap=True,
        )
        return

    console.print(f"[green]Local store restored:[/green] {report.destination}")
    console.print(f"Source: {report.source}")
    console.print(
        f"Schema version: {report.schema_version}; size: {report.size_bytes} bytes"
    )
    if report.pre_restore_backup is None:
        console.print("[dim]No pre-restore backup was created.[/dim]")
    else:
        console.print(
            f"[yellow]Previous local store preserved:[/yellow] {report.pre_restore_backup}"
        )


@app.command("lint-results")
def lint_results(
    path: Path = typer.Argument(..., exists=True, file_okay=True, dir_okay=False, readable=True),
    output_format: str = typer.Option(
        "text", "--format", help="Output format: text or json."
    ),
) -> None:
    """Summarize a local Ruff JSON report without running the linter."""
    selected_format = output_format.lower()
    if selected_format not in {"text", "json"}:
        raise typer.BadParameter("Choose either 'text' or 'json'.")
    try:
        report = parse_ruff_json_report(path)
    except (OSError, ValueError) as exc:
        console.print(f"[red]Lint report parsing failed:[/red] {exc}")
        raise typer.Exit(code=1) from exc

    if selected_format == "json":
        console.print(json.dumps(ruff_report_to_dict(report), indent=2), markup=False)
        return

    summary = Table(title="OMNORA Ruff report")
    summary.add_column("Metric", style="cyan")
    summary.add_column("Result", justify="right")
    summary.add_row("Diagnostics", str(report.diagnostics))
    summary.add_row("Files affected", str(report.files_affected))
    console.print(summary)

    if report.findings:
        details = Table(title="Lint diagnostics")
        details.add_column("Rule")
        details.add_column("Location")
        details.add_column("Message")
        for item in report.findings:
            details.add_row(item.code, f"{item.path}:{item.line}:{item.column}", item.message)
        console.print(details)
    console.print("[green]Local lint report parsed. No linter was executed.[/green]")


@app.command("coverage-results")
def coverage_results(
    path: Path = typer.Argument(..., exists=True, file_okay=True, dir_okay=False, readable=True),
    output_format: str = typer.Option(
        "text", "--format", help="Output format: text or json."
    ),
) -> None:
    """Summarize a local coverage XML report without running tests."""
    selected_format = output_format.lower()
    if selected_format not in {"text", "json"}:
        raise typer.BadParameter("Choose either 'text' or 'json'.")
    try:
        report = parse_coverage_xml_report(path)
    except (OSError, ValueError) as exc:
        console.print(f"[red]Coverage report parsing failed:[/red] {exc}")
        raise typer.Exit(code=1) from exc

    if selected_format == "json":
        console.print(json.dumps(coverage_report_to_dict(report), indent=2), markup=False)
        return

    summary = Table(title="OMNORA coverage report")
    summary.add_column("Metric", style="cyan")
    summary.add_column("Result", justify="right")
    summary.add_row(
        "Line coverage",
        f"{report.lines_covered}/{report.lines_valid} ({report.line_percent:.2f}%)",
    )
    branch_percent = (
        f"{report.branch_percent:.2f}%"
        if report.branch_percent is not None
        else "not reported"
    )
    summary.add_row(
        "Branch coverage",
        f"{report.branches_covered}/{report.branches_valid} ({branch_percent})",
    )
    console.print(summary)
    console.print("[green]Local coverage report parsed. No tests were executed.[/green]")


@app.command("plan-checks")
def plan_checks(
    path: Path = typer.Argument(..., exists=True, file_okay=False, dir_okay=True, readable=True),
    output_format: str = typer.Option(
        "text", "--format", help="Output format: text or json."
    ),
) -> None:
    """Preview common project checks from manifests; never execute commands."""
    selected_format = output_format.lower()
    if selected_format not in {"text", "json"}:
        raise typer.BadParameter("Choose either 'text' or 'json'.")
    try:
        report = build_workflow_plan(path)
    except (OSError, ValueError) as exc:
        console.print(f"[red]Workflow plan failed:[/red] {exc}")
        raise typer.Exit(code=1) from exc

    if selected_format == "json":
        console.print(json.dumps(workflow_plan_to_dict(report), indent=2), markup=False)
        return

    console.print(f"[bold]Project types:[/bold] {', '.join(report.project_types) or 'Unknown'}")
    if report.steps:
        table = Table(title="Suggested checks — preview only")
        table.add_column("Step")
        table.add_column("Command")
        table.add_column("Detected from")
        table.add_column("Reason")
        for item in report.steps:
            table.add_row(item.name, item.command, item.manifest, item.reason)
        console.print(table)
    else:
        console.print("[yellow]No checks could be inferred from supported manifests.[/yellow]")
    for note in report.notes:
        console.print(f"[dim]{note}[/dim]")


@app.command("explain-health")
def explain_health(
    path: Path = typer.Argument(..., exists=True, file_okay=False, dir_okay=True, readable=True),
    model: str = typer.Option(..., "--model", help="Explicit local Ollama model name."),
    base_url: str = typer.Option(
        "http://127.0.0.1:11434",
        "--base-url",
        help="Literal loopback Ollama address only.",
    ),
    timeout_seconds: int = typer.Option(30, min=1, max=120, help="Local request timeout."),
) -> None:
    """Explain aggregate project-health metrics with an explicitly selected local model."""
    try:
        report = build_project_health_report(path)
        explanation = OllamaExplainer(
            model,
            base_url=base_url,
            timeout_seconds=timeout_seconds,
        ).explain(report)
    except (OSError, ValueError, RuntimeError) as exc:
        console.print(f"[red]Local explanation failed:[/red] {exc}")
        raise typer.Exit(code=1) from exc

    console.print(f"[bold]Local model:[/bold] {explanation.model}")
    console.print("[dim]Generated locally from aggregate metrics; review independently.[/dim]")
    console.print(explanation.explanation, markup=False)


if __name__ == "__main__":
    app()
