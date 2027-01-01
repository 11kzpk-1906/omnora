"""Public API and command registration smoke tests."""

import tomllib
from pathlib import Path

from typer.testing import CliRunner

import omnora
import omnora.core as core
import omnora.intelligence as intelligence
from omnora.cli import app

REPO_ROOT = Path(__file__).resolve().parents[1]


def test_public_core_exports_are_available() -> None:
    for name in core.__all__:
        assert hasattr(core, name)


def test_public_intelligence_exports_are_available() -> None:
    for name in intelligence.__all__:
        assert hasattr(intelligence, name)


def test_python_stage_commands_are_registered() -> None:
    result = CliRunner().invoke(app, ["--help"])

    assert result.exit_code == 0
    for command in (
        "health",
        "discover-tests",
        "test-results",
        "dependency-graph",
        "review-patterns",
        "assess-risk",
        "lint-results",
        "coverage-results",
        "snapshot",
        "history",
        "activity",
        "integrity",
        "backup",
        "restore-backup",
        "prune",
        "export-data",
        "import-data",
        "plan-checks",
        "explain-health",
    ):
        assert command in result.output


def test_package_version_matches_pyproject() -> None:
    with (REPO_ROOT / "pyproject.toml").open("rb") as stream:
        metadata = tomllib.load(stream)
    assert metadata["project"]["version"] == omnora.__version__


def test_python_api_docs_name_each_entry_point() -> None:
    docs = (REPO_ROOT / "docs" / "architecture" / "python-api.md").read_text(
        encoding="utf-8"
    )
    for name in (
        "inspect_project",
        "analyze_python_project",
        "find_duplicate_python_code",
        "build_project_health_report",
        "project_health_to_sarif",
        "discover_python_tests",
        "parse_junit_report",
        "analyze_python_imports",
        "analyze_python_patterns",
        "assess_project_risk",
        "risk_report_to_dict",
        "parse_ruff_json_report",
        "parse_coverage_xml_report",
        "build_workflow_plan",
        "OllamaExplainer",
        "list_activity_events",
        "integrity_check",
        "backup",
        "restore_backup",
        "prune_history",
        "export_data",
        "import_data",
    ):
        assert name in docs
