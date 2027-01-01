"""CLI integration tests for local store maintenance commands."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from typer.testing import CliRunner

from omnora.cli import app
from omnora.core.database import Database

runner = CliRunner()


@pytest.fixture
def store_env(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    from omnora.core import config

    monkeypatch.setattr(config, "get_config_dir", lambda: tmp_path / "config")
    monkeypatch.setattr(config, "get_data_dir", lambda: tmp_path / "data")
    return tmp_path


def _init_project(tmp_path: Path) -> Path:
    project = tmp_path / "sample-project"
    project.mkdir()
    return project


def test_activity_command_text_filter_and_json(store_env: Path) -> None:
    before_init = runner.invoke(app, ["activity"])
    assert before_init.exit_code == 1
    assert "Activity lookup failed" in before_init.stdout
    assert "omnora init" in before_init.stdout

    assert runner.invoke(app, ["init"]).exit_code == 0
    empty = runner.invoke(app, ["activity"])
    assert empty.exit_code == 0
    assert "No local activity events found" in empty.stdout

    project = _init_project(store_env)
    assert runner.invoke(app, ["register-project", str(project)]).exit_code == 0

    as_text = runner.invoke(app, ["activity"], env={"COLUMNS": "300"})
    assert as_text.exit_code == 0
    assert "OMNORA local activity" in as_text.stdout
    assert "project.registered" in as_text.stdout

    as_json = runner.invoke(app, ["activity", "--format", "json"])
    assert as_json.exit_code == 0, as_json.stdout
    events = json.loads(as_json.stdout)
    assert events[0]["event_type"] == "project.registered"
    assert events[0]["payload"] == {"project_id": 1}

    filtered = runner.invoke(
        app,
        ["activity", "--type", "project.registered", "--format", "json"],
    )
    assert filtered.exit_code == 0
    assert len(json.loads(filtered.stdout)) == 1

    missing = runner.invoke(app, ["activity", "--type", "does.not.exist"])
    assert missing.exit_code == 0
    assert "No local activity events found" in missing.stdout

    invalid = runner.invoke(app, ["activity", "--format", "xml"])
    assert invalid.exit_code == 2
    assert "Choose either 'text' or 'json'" in invalid.output


def test_integrity_command_text_json_and_corrupt_store(store_env: Path) -> None:
    before_init = runner.invoke(app, ["integrity"])
    assert before_init.exit_code == 1
    assert "Integrity check failed" in before_init.stdout
    assert "omnora init" in before_init.stdout

    assert runner.invoke(app, ["init"]).exit_code == 0
    ok_text = runner.invoke(app, ["integrity"])
    assert ok_text.exit_code == 0
    assert "Local store integrity: ok" in ok_text.stdout
    assert "Schema version" in ok_text.stdout

    ok_json = runner.invoke(app, ["integrity", "--format", "json"])
    assert ok_json.exit_code == 0, ok_json.stdout
    report = json.loads(ok_json.stdout)
    assert report["ok"] is True
    assert report["schema_version"] == 4
    assert report["messages"] == []
    assert report["foreign_key_violations"] == 0
    assert report["size_bytes"] > 0

    invalid = runner.invoke(app, ["integrity", "--format", "xml"])
    assert invalid.exit_code == 2
    assert "Choose either 'text' or 'json'" in invalid.output

    corrupt_path = store_env / "data" / "omnora.sqlite3"
    corrupt_path.write_text("not a sqlite database", encoding="utf-8")
    corrupt_text = runner.invoke(app, ["integrity"])
    assert corrupt_text.exit_code == 1
    assert "issues found" in corrupt_text.stdout

    corrupt_json = runner.invoke(app, ["integrity", "--format", "json"])
    assert corrupt_json.exit_code == 1
    corrupt_report = json.loads(corrupt_json.stdout)
    assert corrupt_report["ok"] is False
    assert corrupt_report["messages"]


def test_backup_command_overwrite_and_guards(store_env: Path) -> None:
    destination = store_env / "backup.sqlite3"
    before_init = runner.invoke(app, ["backup", str(destination)])
    assert before_init.exit_code == 1
    assert "Backup failed" in before_init.stdout
    assert "omnora init" in before_init.stdout

    assert runner.invoke(app, ["init"]).exit_code == 0
    project = _init_project(store_env)
    assert runner.invoke(app, ["register-project", str(project)]).exit_code == 0

    created = runner.invoke(app, ["backup", str(destination)])
    assert created.exit_code == 0, created.stdout
    assert "Backup written" in created.stdout
    assert "schema version: 4" in created.stdout
    assert destination.exists()

    existing = runner.invoke(app, ["backup", str(destination)])
    assert existing.exit_code == 1
    assert "Backup failed" in existing.stdout
    assert "overwrite=True" in existing.stdout

    overwritten = runner.invoke(
        app, ["backup", str(destination), "--overwrite"]
    )
    assert overwritten.exit_code == 0, overwritten.stdout

    directory = store_env / "directory"
    directory.mkdir()
    invalid_destination = runner.invoke(app, ["backup", str(directory)])
    assert invalid_destination.exit_code == 1
    assert "Backup failed" in invalid_destination.stdout


def test_export_and_import_commands(store_env: Path) -> None:
    export_path = store_env / "export.json"
    before_init_export = runner.invoke(app, ["export-data", str(export_path)])
    assert before_init_export.exit_code == 1
    assert "Export failed" in before_init_export.stdout
    assert "omnora init" in before_init_export.stdout

    early_source = store_env / "early.json"
    early_source.write_text("{}", encoding="utf-8")
    before_init_import = runner.invoke(app, ["import-data", str(early_source)])
    assert before_init_import.exit_code == 1
    assert "Import failed" in before_init_import.stdout
    assert "omnora init" in before_init_import.stdout

    assert runner.invoke(app, ["init"]).exit_code == 0
    project = _init_project(store_env)
    assert runner.invoke(app, ["register-project", str(project)]).exit_code == 0

    exported = runner.invoke(app, ["export-data", str(export_path)])
    assert exported.exit_code == 0, exported.stdout
    assert "Local data exported" in exported.stdout
    assert "Registered projects: 1" in exported.stdout
    assert "snapshots: 0" in exported.stdout
    assert "activity events: 1" in exported.stdout
    assert "Review exports before sharing" in exported.stdout
    assert json.loads(export_path.read_text(encoding="utf-8"))["format"] == (
        "omnora.local-export"
    )

    existing = runner.invoke(app, ["export-data", str(export_path)])
    assert existing.exit_code == 1
    assert "Export failed" in existing.stdout
    assert "overwrite=True" in existing.stdout

    overwritten = runner.invoke(
        app, ["export-data", str(export_path), "--overwrite"]
    )
    assert overwritten.exit_code == 0, overwritten.stdout

    imported = runner.invoke(app, ["import-data", str(export_path)])
    assert imported.exit_code == 0, imported.stdout
    assert "Imported local data" in imported.stdout
    assert "Registered projects: 0 added, 1 skipped" in imported.stdout
    assert "Snapshots: 0 added, 0 skipped" in imported.stdout
    assert "Activity events: 0 added, 2 skipped" in imported.stdout

    invalid_source = store_env / "invalid.json"
    invalid_source.write_text("not json", encoding="utf-8")
    invalid = runner.invoke(app, ["import-data", str(invalid_source)])
    assert invalid.exit_code == 1
    assert "Import failed" in invalid.stdout
    assert "valid UTF-8 JSON" in invalid.stdout

    directory = store_env / "directory"
    directory.mkdir()
    rejected_directory = runner.invoke(
        app, ["export-data", str(directory)]
    )
    assert rejected_directory.exit_code == 1
    assert "Export failed" in rejected_directory.stdout


def test_store_command_failures_are_reported(
    store_env: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def boom(self: object, *args: object, **kwargs: object) -> None:
        raise RuntimeError("db gone")

    monkeypatch.setattr(Database, "integrity_check", boom)
    failed_integrity = runner.invoke(app, ["integrity"])
    assert failed_integrity.exit_code == 1
    assert "Integrity check failed" in failed_integrity.stdout

    monkeypatch.setattr(Database, "list_activity_events", boom)
    failed_activity = runner.invoke(app, ["activity"])
    assert failed_activity.exit_code == 1
    assert "Activity lookup failed" in failed_activity.stdout

    monkeypatch.setattr(Database, "backup", boom)
    failed_backup = runner.invoke(app, ["backup", str(store_env / "backup.db")])
    assert failed_backup.exit_code == 1
    assert "Backup failed" in failed_backup.stdout

    monkeypatch.setattr(Database, "export_data", boom)
    failed_export = runner.invoke(
        app, ["export-data", str(store_env / "export.json")]
    )
    assert failed_export.exit_code == 1
    assert "Export failed" in failed_export.stdout

    source = store_env / "source.json"
    source.write_text("{}", encoding="utf-8")
    monkeypatch.setattr(Database, "import_data", boom)
    failed_import = runner.invoke(app, ["import-data", str(source)])
    assert failed_import.exit_code == 1
    assert "Import failed" in failed_import.stdout
