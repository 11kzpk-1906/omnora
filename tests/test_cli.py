"""Tests for the initial OMNORA CLI."""

from typer.testing import CliRunner

from omnora import __version__
from omnora.cli import app

runner = CliRunner()


def test_version_command() -> None:
    result = runner.invoke(app, ["version"])

    assert result.exit_code == 0
    assert __version__ in result.stdout


def test_doctor_command() -> None:
    result = runner.invoke(app, ["doctor"])

    assert result.exit_code == 0
    assert "environment diagnostics" in result.stdout
    assert "Network access" in result.stdout
