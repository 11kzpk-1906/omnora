"""Command-line interface for OMNORA."""

from __future__ import annotations

import platform
import sys
from pathlib import Path

import typer
from rich.console import Console
from rich.table import Table

from omnora import __version__

app = typer.Typer(
    name="omnora",
    help="Local-first engineering productivity toolkit.",
    no_args_is_help=True,
    add_completion=True,
)
console = Console()


@app.command()
def version() -> None:
    """Show the installed OMNORA version."""
    console.print(f"OMNORA [bold cyan]v{__version__}[/bold cyan]")


@app.command()
def doctor() -> None:
    """Check the local runtime environment without sending data anywhere."""
    table = Table(title="OMNORA environment diagnostics")
    table.add_column("Check", style="cyan")
    table.add_column("Result")

    table.add_row("OMNORA", f"v{__version__}")
    table.add_row("Python", sys.version.split()[0])
    table.add_row("Platform", f"{platform.system()} {platform.release()}")
    table.add_row("Architecture", platform.machine())
    table.add_row("Home directory", str(Path.home()))
    table.add_row("Network access", "Not used by this command")

    console.print(table)
    console.print("[green]Local environment check completed.[/green]")


if __name__ == "__main__":
    app()
