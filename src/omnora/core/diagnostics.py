"""Explainable runtime checks that never contact external services."""

from __future__ import annotations

import platform
import shutil
import sys
from dataclasses import dataclass
from pathlib import Path

from omnora import __version__
from omnora.intelligence._native import native_status


@dataclass(frozen=True, slots=True)
class DiagnosticResult:
    name: str
    status: str
    details: str


def run_diagnostics(data_dir: Path | None = None) -> list[DiagnosticResult]:
    """Run read-only checks and return structured results."""
    results = [
        DiagnosticResult("OMNORA", "ok", f"Version {__version__}"),
        DiagnosticResult("Python", "ok" if sys.version_info >= (3, 11) else "warning",
                         platform.python_version()),
        DiagnosticResult("Platform", "ok", f"{platform.system()} {platform.release()}"),
        DiagnosticResult("Architecture", "ok", platform.machine() or "unknown"),
        DiagnosticResult("Native acceleration", "ok", native_status()),
        DiagnosticResult("Network", "ok", "No network access performed"),
    ]
    target = data_dir or Path.home()
    free_bytes = shutil.disk_usage(target if target.exists() else Path.home()).free
    results.append(
        DiagnosticResult("Disk space", "ok" if free_bytes > 100 * 1024 * 1024 else "warning",
                         f"{free_bytes // (1024 * 1024)} MiB available")
    )
    return results
