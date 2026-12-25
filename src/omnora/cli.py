"""Command-line interface for OMNORA."""

from __future__ import annotations

import typer
from rich.console import Console
from rich.table import Table

from omnora import __version__
from omnora.core.config import get_config_dir, load_config
from omnora.core.database import Database
from omnora.core.diagnostics import run_diagnostics
from omnora.core.logging import configure_logging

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


if __name__ == "__main__":
    app()
