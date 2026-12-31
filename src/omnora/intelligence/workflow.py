"""Safe, preview-only developer workflow plans based on project manifests."""

from __future__ import annotations

import json
import tomllib
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

from omnora.intelligence._bounded_files import FileLimitExceeded, read_bounded_bytes

MAX_MANIFEST_BYTES = 1_000_000


@dataclass(frozen=True, slots=True)
class WorkflowStep:
    """A suggested command; OMNORA never executes workflow steps automatically."""

    name: str
    command: str
    reason: str
    manifest: str


@dataclass(frozen=True, slots=True)
class WorkflowPlanReport:
    """A local preview of common project validation commands."""

    root: Path
    project_types: tuple[str, ...]
    steps: tuple[WorkflowStep, ...]
    notes: tuple[str, ...]


def _read_manifest(path: Path) -> tuple[dict[str, Any] | None, str | None]:
    if not path.is_file():
        return None, None
    try:
        raw = read_bounded_bytes(path, max_bytes=MAX_MANIFEST_BYTES)
    except FileLimitExceeded:
        return None, f"{path.name} exceeds the manifest size limit and was ignored."
    except OSError:
        return None, f"{path.name} could not be read and was ignored."

    try:
        if path.suffix == ".toml":
            data = tomllib.loads(raw.decode("utf-8"))
        else:
            data = json.loads(raw)
    except (UnicodeError, ValueError, RecursionError):
        return None, f"{path.name} could not be parsed and was ignored."
    if not isinstance(data, dict):
        return None, f"{path.name} did not contain an object and was ignored."
    return data, None


def build_workflow_plan(root: Path | str) -> WorkflowPlanReport:
    """Suggest common checks from root-level manifests without executing commands."""
    project = Path(root).expanduser()
    if not project.exists():
        raise FileNotFoundError(f"Project path does not exist: {project}")
    if not project.is_dir():
        raise NotADirectoryError(f"Project path is not a directory: {project}")

    steps: list[WorkflowStep] = []
    project_types: list[str] = []
    notes: list[str] = []

    pyproject, warning = _read_manifest(project / "pyproject.toml")
    if warning:
        notes.append(warning)
    if pyproject is not None or (project / "setup.py").is_file():
        project_types.append("Python")
        project_config = pyproject or {}
        project_metadata = project_config.get("project", {})
        if not isinstance(project_metadata, dict):
            project_metadata = {}
        tools = project_config.get("tool", {})
        if not isinstance(tools, dict):
            tools = {}
        optional = project_metadata.get("optional-dependencies", {})
        dependencies = project_metadata.get("dependencies", [])
        dev_dependencies = optional.get("dev", []) if isinstance(optional, dict) else []
        declared = {
            str(item).lower().split("[", 1)[0].split(">", 1)[0].split("=", 1)[0]
            for item in [*dependencies, *dev_dependencies]
            if isinstance(item, str)
        } if isinstance(dependencies, list) and isinstance(dev_dependencies, list) else set()

        if (project / "tests").is_dir() or any(
            item.is_file() and (item.name.startswith("test_") or item.stem.endswith("_test"))
            for item in project.iterdir()
        ):
            steps.append(
                WorkflowStep(
                    "Python tests",
                    "python -m pytest",
                    "A test directory or conventional test file is present.",
                    "project layout",
                )
            )
        if "ruff" in tools or "ruff" in declared:
            steps.append(
                WorkflowStep(
                    "Python lint",
                    "ruff check .",
                    "Ruff is configured or declared as a project dependency.",
                    "pyproject.toml",
                )
            )
        if "mypy" in tools or "mypy" in declared:
            steps.append(
                WorkflowStep(
                    "Python type checking",
                    "mypy src",
                    "Mypy is configured or declared as a project dependency.",
                    "pyproject.toml",
                )
            )
        if "build-system" in project_config or (project / "setup.py").is_file():
            steps.append(
                WorkflowStep(
                    "Python package build",
                    "python -m build",
                    "A Python packaging configuration is present.",
                    "pyproject.toml or setup.py",
                )
            )

    package_json, warning = _read_manifest(project / "package.json")
    if warning:
        notes.append(warning)
    if package_json is not None:
        project_types.append("Node.js")
        scripts = package_json.get("scripts", {})
        if isinstance(scripts, dict):
            manager = (
                "pnpm"
                if (project / "pnpm-lock.yaml").is_file()
                else "yarn"
                if (project / "yarn.lock").is_file()
                else "npm"
            )
            for script, label in (
                ("test", "Node.js tests"),
                ("lint", "Node.js lint"),
                ("build", "Node.js build"),
            ):
                if isinstance(scripts.get(script), str):
                    steps.append(
                        WorkflowStep(
                            label,
                            f"{manager} run {script}",
                            f"The '{script}' script is declared in package.json.",
                            "package.json",
                        )
                    )

    if (project / "Cargo.toml").is_file():
        project_types.append("Rust")
        steps.extend(
            (
                WorkflowStep(
                    "Rust tests",
                    "cargo test",
                    "Cargo.toml is present.",
                    "Cargo.toml",
                ),
                WorkflowStep(
                    "Rust lint",
                    "cargo clippy --all-targets --all-features",
                    "Cargo.toml is present.",
                    "Cargo.toml",
                ),
            )
        )

    if (project / "go.mod").is_file():
        project_types.append("Go")
        steps.extend(
            (
                WorkflowStep("Go tests", "go test ./...", "go.mod is present.", "go.mod"),
                WorkflowStep("Go vet", "go vet ./...", "go.mod is present.", "go.mod"),
            )
        )

    if (project / "pom.xml").is_file():
        project_types.append("Maven")
        steps.extend(
            (
                WorkflowStep("Maven tests", "mvn test", "pom.xml is present.", "pom.xml"),
                WorkflowStep(
                    "Maven package",
                    "mvn package",
                    "pom.xml is present.",
                    "pom.xml",
                ),
            )
        )

    if not project_types:
        notes.append(
            "No supported root-level project manifest was found; no commands were suggested."
        )
    notes.append(
        "Preview only: commands are suggestions. Review them and run them yourself; "
        "OMNORA does not execute shell commands."
    )

    return WorkflowPlanReport(
        root=project.resolve(),
        project_types=tuple(sorted(set(project_types))),
        steps=tuple(steps),
        notes=tuple(notes),
    )


def workflow_plan_to_dict(report: WorkflowPlanReport) -> dict[str, object]:
    """Convert a workflow plan into JSON-compatible values."""
    result = asdict(report)
    result["root"] = str(report.root)
    return result
