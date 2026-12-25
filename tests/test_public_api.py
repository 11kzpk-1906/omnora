"""Public API and command registration smoke tests."""

from typer.testing import CliRunner

import omnora.intelligence as intelligence
from omnora.cli import app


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
        "lint-results",
        "coverage-results",
        "snapshot",
        "history",
        "plan-checks",
        "explain-health",
    ):
        assert command in result.output
