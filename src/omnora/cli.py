"""Command-line interface for OMNORA."""

from __future__ import annotations

from pathlib import Path

import typer
from rich.console import Console
from rich.table import Table

from omnora import __version__
from omnora.core.config import get_config_dir, load_config
from omnora.core.database import Database
from omnora.core.diagnostics import run_diagnostics
from omnora.core.logging import configure_logging
from omnora.intelligence.duplicates import find_duplicate_python_code
from omnora.intelligence.health import analyze_project_health
from omnora.intelligence.inspector import inspect_project
from omnora.intelligence.maintainability import analyze_python_project

app = typer.Typer(
    name="omnora",
    help="Local-first engineering productivity toolkit.",
    no_args_is_help=True,
    add_completion=True,
)
console = Console()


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

    console.print("[green]Read-only inspection complete. No files were changed or uploaded.[/green]")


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


@app.command("report")
def project_report(
    path: Path = typer.Argument(..., exists=True, file_okay=False, dir_okay=True, readable=True),
) -> None:
    """Build an explainable, read-only engineering health report."""
    try:
        report = analyze_project_health(path)
    except (OSError, ValueError) as exc:
        console.print(f"[red]Project report failed:[/red] {exc}")
        raise typer.Exit(code=1) from exc

    summary = Table(title="OMNORA project health report")
    summary.add_column("Metric", style="cyan")
    summary.add_column("Result", justify="right")
    summary.add_row("Project", str(report.root))
    summary.add_row("Source files", str(report.source_files))
    summary.add_row("Lines", str(report.total_lines))
    summary.add_row("Python files", str(report.python_files))
    summary.add_row("Python classes / functions", f"{report.python_classes} / {report.python_functions}")
    summary.add_row("Structural duplicate groups", str(report.duplicate_groups))
    summary.add_row("TODO / FIXME markers", str(report.todo_markers))
    summary.add_row("Skipped files", str(report.skipped_files))
    summary.add_row("Python syntax errors", str(report.syntax_errors))
    summary.add_row("Recommendations", str(len(report.recommendations)))
    console.print(summary)

    if report.recommendations:
        findings = Table(title="Evidence-backed recommendations")
        findings.add_column("Priority")
        findings.add_column("Category")
        findings.add_column("Finding")
        findings.add_column("Evidence")
        findings.add_column("Suggested action")
        for item in report.recommendations:
            findings.add_row(
                item.priority,
                item.category,
                item.title,
                item.evidence,
                item.action,
            )
        console.print(findings)
    else:
        console.print("[green]No review signals were found within the analyzed scope.[/green]")
    console.print(
        "[green]Read-only report complete. No source files were changed or uploaded.[/green]"
    )


if __name__ == "__main__":
    app()
