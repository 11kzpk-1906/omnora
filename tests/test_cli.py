"""CLI integration tests."""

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
    assert "Network" in result.stdout
    assert "No network requests" in result.stdout


def test_config_path_command() -> None:
    result = runner.invoke(app, ["config-path"])
    assert result.exit_code == 0
    assert "omnora" in result.stdout.lower()


def test_init_command_creates_local_database(tmp_path, monkeypatch) -> None:
    from omnora.core import config

    monkeypatch.setattr(config, "get_config_dir", lambda: tmp_path / "config")
    monkeypatch.setattr(config, "get_data_dir", lambda: tmp_path / "data")
    result = runner.invoke(app, ["init"])
    assert result.exit_code == 0
    assert (tmp_path / "data" / "omnora.sqlite3").exists()


def test_inspect_command_reports_source_metrics(tmp_path) -> None:
    (tmp_path / "sample.py").write_text("pass\n# TODO: example\n", encoding="utf-8")
    result = runner.invoke(app, ["inspect", str(tmp_path)])
    assert result.exit_code == 0
    assert "Source files analyzed" in result.stdout
    assert "TODO / FIXME markers" in result.stdout
    assert "No files were changed or uploaded" in result.stdout


def test_project_registry_cli_commands(tmp_path, monkeypatch) -> None:
    from omnora.core import config

    monkeypatch.setattr(config, "get_config_dir", lambda: tmp_path / "config")
    monkeypatch.setattr(config, "get_data_dir", lambda: tmp_path / "data")

    initialized = runner.invoke(app, ["init"])
    assert initialized.exit_code == 0

    project = tmp_path / "sample-project"
    project.mkdir()

    registered = runner.invoke(
        app,
        ["register-project", str(project), "--name", "Sample"],
    )
    assert registered.exit_code == 0
    assert "Registered project #1" in registered.stdout

    # Wide COLUMNS so Rich does not truncate the long temp path in the table.
    listed = runner.invoke(app, ["list-projects"], env={"COLUMNS": "300"})
    assert listed.exit_code == 0
    assert "Sample" in listed.stdout
    assert str(project.resolve()) in listed.stdout

    removed = runner.invoke(app, ["unregister-project", "1"])
    assert removed.exit_code == 0
    assert "Removed registration" in removed.stdout
    assert project.exists()

    listed_again = runner.invoke(app, ["list-projects"])
    assert listed_again.exit_code == 0
    assert "No projects registered" in listed_again.stdout
