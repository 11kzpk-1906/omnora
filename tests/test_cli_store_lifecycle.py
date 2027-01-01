"""CLI integration tests for local store retention and restore commands."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from typer.testing import CliRunner

from omnora.cli import app
from omnora.core.database import SCHEMA_VERSION, Database

runner = CliRunner()


@pytest.fixture
def store_env(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    from omnora.core import config

    monkeypatch.setattr(config, "get_config_dir", lambda: tmp_path / "config")
    monkeypatch.setattr(config, "get_data_dir", lambda: tmp_path / "data")
    return tmp_path


def _project(root: Path, name: str) -> Path:
    project = root / name
    project.mkdir()
    return project


def test_prune_command_preview_apply_json_and_guards(store_env: Path) -> None:
    before_init = runner.invoke(app, ["prune", "--keep-activity", "5"])
    assert before_init.exit_code == 1
    assert "Prune failed" in before_init.stdout
    assert "omnora init" in before_init.stdout

    assert runner.invoke(app, ["init"]).exit_code == 0
    project = _project(store_env, "sample-project")
    assert runner.invoke(app, ["register-project", str(project)]).exit_code == 0
    database = Database(store_env / "data" / "omnora.sqlite3")
    for index in range(3):
        database.save_project_snapshot(project, f'{{"run": {index}}}')

    preview = runner.invoke(
        app,
        ["prune", "--keep-snapshots", "1", "--keep-activity", "2"],
        env={"COLUMNS": "300"},
    )
    assert preview.exit_code == 0, preview.stdout
    assert "Prune preview - no changes made." in preview.stdout
    assert "not set" in preview.stdout
    assert "2 removed, 1 remaining" in preview.stdout
    assert "2 removed, 2 remaining" in preview.stdout
    assert "Re-run with --apply" in preview.stdout

    preview_json = runner.invoke(
        app,
        [
            "prune",
            "--keep-snapshots",
            "1",
            "--keep-activity",
            "2",
            "--format",
            "json",
        ],
    )
    assert preview_json.exit_code == 0, preview_json.stdout
    preview_payload = json.loads(preview_json.stdout)
    assert preview_payload == {
        "activity_events_remaining": 2,
        "activity_events_removed": 2,
        "cutoff": None,
        "dry_run": True,
        "snapshots_remaining": 1,
        "snapshots_removed": 2,
    }
    assert len(database.list_project_snapshots(project)) == 3

    applied = runner.invoke(
        app,
        [
            "prune",
            "--keep-snapshots",
            "1",
            "--keep-activity",
            "2",
            "--apply",
        ],
    )
    assert applied.exit_code == 0, applied.stdout
    assert "Local history pruned." in applied.stdout
    assert "2 removed, 1 remaining" in applied.stdout
    assert "2 removed, 3 remaining" in applied.stdout
    assert len(database.list_project_snapshots(project)) == 1
    events = database.list_activity_events()
    assert len(events) == 3
    assert events[0].event_type == "store.pruned"

    applied_json = runner.invoke(
        app,
        [
            "prune",
            "--keep-activity",
            "2",
            "--apply",
            "--format",
            "json",
        ],
    )
    assert applied_json.exit_code == 0, applied_json.stdout
    applied_payload = json.loads(applied_json.stdout)
    assert applied_payload["dry_run"] is False
    assert applied_payload["snapshots_removed"] == 0
    assert applied_payload["snapshots_remaining"] == 1
    assert applied_payload["activity_events_removed"] == 1
    assert applied_payload["activity_events_remaining"] == 3

    invalid = runner.invoke(
        app,
        ["prune", "--keep-activity", "1", "--format", "xml"],
    )
    assert invalid.exit_code == 2
    assert "Choose either 'text' or 'json'" in invalid.output

    no_rules = runner.invoke(app, ["prune"])
    assert no_rules.exit_code == 1
    assert "Prune failed" in no_rules.stdout
    assert "At least one retention rule" in no_rules.stdout


def test_restore_backup_command_text_json_and_guards(store_env: Path) -> None:
    invalid = store_env / "invalid.sqlite3"
    invalid.write_text("not a database", encoding="utf-8")
    failed = runner.invoke(app, ["restore-backup", str(invalid)])
    assert failed.exit_code == 1
    assert "Restore failed" in failed.stdout
    assert "not a valid SQLite OMNORA database" in failed.stdout

    bad_format = runner.invoke(
        app,
        ["restore-backup", str(invalid), "--format", "xml"],
    )
    assert bad_format.exit_code == 2
    assert "Choose either 'text' or 'json'" in bad_format.output

    assert runner.invoke(app, ["init"]).exit_code == 0
    old_project = _project(store_env, "old-project")
    assert runner.invoke(app, ["register-project", str(old_project)]).exit_code == 0
    backup_path = store_env / "backup.sqlite3"
    created = runner.invoke(app, ["backup", str(backup_path)])
    assert created.exit_code == 0, created.stdout

    new_project = _project(store_env, "new-project")
    assert runner.invoke(app, ["register-project", str(new_project)]).exit_code == 0
    data_dir = store_env / "data"

    restored_text = runner.invoke(
        app,
        ["restore-backup", str(backup_path)],
        env={"COLUMNS": "300"},
    )
    assert restored_text.exit_code == 0, restored_text.stdout
    assert "Local store restored" in restored_text.stdout
    assert "Schema version: 4" in restored_text.stdout
    assert "Previous local store preserved" in restored_text.stdout
    pre_restore_files = list(data_dir.glob("*.pre-restore-*.bak"))
    assert len(pre_restore_files) == 1

    listed = runner.invoke(app, ["list-projects"], env={"COLUMNS": "300"})
    assert listed.exit_code == 0
    assert "old-project" in listed.stdout
    assert "new-project" not in listed.stdout

    assert runner.invoke(app, ["register-project", str(new_project)]).exit_code == 0
    restored_json = runner.invoke(
        app,
        [
            "restore-backup",
            str(backup_path),
            "--no-pre-restore-backup",
            "--format",
            "json",
        ],
    )
    assert restored_json.exit_code == 0, restored_json.stdout
    payload = json.loads(restored_json.stdout)
    assert payload["source"] == str(backup_path.resolve())
    assert payload["destination"] == str(
        (data_dir / "omnora.sqlite3").resolve()
    )
    assert payload["pre_restore_backup"] is None
    assert payload["schema_version"] == SCHEMA_VERSION
    assert payload["size_bytes"] > 0
    assert payload["restored_at"]
    assert list(data_dir.glob("*.pre-restore-*.bak")) == pre_restore_files

    assert runner.invoke(app, ["register-project", str(new_project)]).exit_code == 0
    restored_without_copy = runner.invoke(
        app,
        ["restore-backup", str(backup_path), "--no-pre-restore-backup"],
    )
    assert restored_without_copy.exit_code == 0, restored_without_copy.stdout
    assert "No pre-restore backup was created." in restored_without_copy.stdout
    assert list(data_dir.glob("*.pre-restore-*.bak")) == pre_restore_files


def test_lifecycle_command_failures_are_reported(
    store_env: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def boom(self: object, *args: object, **kwargs: object) -> None:
        raise RuntimeError("store unavailable")

    monkeypatch.setattr(Database, "prune_history", boom)
    failed_prune = runner.invoke(app, ["prune", "--keep-activity", "1"])
    assert failed_prune.exit_code == 1
    assert "Prune failed" in failed_prune.stdout

    source = store_env / "source.sqlite3"
    source.write_bytes(b"placeholder")
    monkeypatch.setattr(Database, "restore_backup", boom)
    failed_restore = runner.invoke(app, ["restore-backup", str(source)])
    assert failed_restore.exit_code == 1
    assert "Restore failed" in failed_restore.stdout
