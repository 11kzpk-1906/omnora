"""Tests for local store retention pruning and verified restore workflows."""

from __future__ import annotations

import shutil
import sqlite3
from contextlib import closing
from pathlib import Path
from typing import Any

import pytest

from omnora.core import database as database_module
from omnora.core.database import SCHEMA_VERSION, Database


def _register_project(database: Database, path: Path, name: str) -> None:
    path.mkdir()
    database.register_project(path, name=name)


def test_prune_history_validates_rules_and_initialization(tmp_path: Path) -> None:
    database = Database(tmp_path / "omnora.db")
    with pytest.raises(RuntimeError, match="omnora init"):
        database.prune_history(keep_activity=5)

    database.initialize()
    with pytest.raises(ValueError, match="At least one retention rule"):
        database.prune_history()
    with pytest.raises(ValueError, match="dry_run must be a boolean"):
        database.prune_history(keep_activity=1, dry_run="yes")  # type: ignore[arg-type]

    for bad_keep in (0, 100_001, True):
        with pytest.raises(ValueError, match="keep_snapshots must be between 1"):
            database.prune_history(keep_snapshots=bad_keep)  # type: ignore[arg-type]
    for bad_activity in (-1, 100_001, True):
        with pytest.raises(ValueError, match="keep_activity must be between 0"):
            database.prune_history(keep_activity=bad_activity)  # type: ignore[arg-type]
    for bad_days in (0, 36_501, True):
        with pytest.raises(ValueError, match="older_than_days must be between 1"):
            database.prune_history(older_than_days=bad_days)  # type: ignore[arg-type]


def test_prune_history_keeps_newest_snapshots_per_project_and_activity(
    tmp_path: Path,
) -> None:
    database = Database(tmp_path / "omnora.db")
    database.initialize()
    first = tmp_path / "first"
    second = tmp_path / "second"
    _register_project(database, first, "First")
    _register_project(database, second, "Second")
    first_ids = [
        database.save_project_snapshot(first, f'{{"run": {index}}}')
        for index in range(4)
    ]
    second_ids = [
        database.save_project_snapshot(second, f'{{"run": {index}}}')
        for index in range(2)
    ]

    preview = database.prune_history(keep_snapshots=2)
    assert preview.dry_run is True
    assert preview.cutoff is None
    assert preview.snapshots_removed == 2
    assert preview.snapshots_remaining == 4
    assert preview.activity_events_removed == 0
    assert preview.activity_events_remaining == 8
    assert len(database.list_project_snapshots(first, limit=100)) == 4
    assert len(database.list_project_snapshots(second, limit=100)) == 2

    applied = database.prune_history(
        keep_snapshots=2,
        keep_activity=5,
        dry_run=False,
    )
    assert applied.dry_run is False
    assert applied.snapshots_removed == 2
    assert applied.snapshots_remaining == 4
    assert applied.activity_events_removed == 3
    assert applied.activity_events_remaining == 6

    remaining_first = database.list_project_snapshots(first, limit=100)
    remaining_second = database.list_project_snapshots(second, limit=100)
    assert [item.snapshot_id for item in remaining_first] == list(
        reversed(first_ids[2:])
    )
    assert [item.snapshot_id for item in remaining_second] == list(
        reversed(second_ids)
    )
    events = database.list_activity_events()
    assert events[0].event_type == "store.pruned"
    assert events[0].payload == {
        "snapshots_removed": 2,
        "activity_events_removed": 3,
        "older_than_days": None,
    }


def test_prune_history_age_cutoff_and_protected_newest_records(
    tmp_path: Path,
) -> None:
    database = Database(tmp_path / "omnora.db")
    database.initialize()
    project = tmp_path / "project"
    _register_project(database, project, "Project")
    normalized = str(project.resolve())
    with closing(database.connect()) as connection:
        with connection:
            for created_at, report in (
                ("2020-01-01T00:00:00+00:00", '{"age": "old-1"}'),
                ("2020-01-02T00:00:00+00:00", '{"age": "old-2"}'),
                ("2026-12-31T00:00:00+00:00", '{"age": "new"}'),
            ):
                connection.execute(
                    """
                    INSERT INTO project_snapshots
                        (project_path, created_at, report_json)
                    VALUES (?, ?, ?)
                    """,
                    (normalized, created_at, report),
                )
            for event_type, created_at in (
                ("old.one", "2020-01-01T00:00:00+00:00"),
                ("old.two", "2020-01-02T00:00:00+00:00"),
            ):
                connection.execute(
                    """
                    INSERT INTO activity_events
                        (event_type, created_at, payload_json)
                    VALUES (?, ?, '{}')
                    """,
                    (event_type, created_at),
                )

    preview = database.prune_history(older_than_days=30)
    assert preview.dry_run is True
    assert preview.cutoff is not None
    assert preview.snapshots_removed == 2
    assert preview.snapshots_remaining == 1
    assert preview.activity_events_removed == 2
    assert preview.activity_events_remaining == 1
    assert len(database.list_project_snapshots(project, limit=100)) == 3
    assert len(database.list_activity_events()) == 3

    applied = database.prune_history(
        older_than_days=30,
        keep_snapshots=1,
        keep_activity=1,
        dry_run=False,
    )
    assert applied.snapshots_removed == 2
    assert applied.snapshots_remaining == 1
    assert applied.activity_events_removed == 1
    assert applied.activity_events_remaining == 3
    assert [item.report_json for item in database.list_project_snapshots(project)] == [
        '{"age": "new"}'
    ]
    events = database.list_activity_events()
    assert events[0].event_type == "store.pruned"
    assert "old.two" in {item.event_type for item in events}
    assert "old.one" not in {item.event_type for item in events}


def test_prune_history_zero_activity_keep_and_noop_apply(tmp_path: Path) -> None:
    database = Database(tmp_path / "omnora.db")
    database.initialize()
    project = tmp_path / "project"
    _register_project(database, project, "Project")

    noop = database.prune_history(keep_snapshots=1, dry_run=False)
    assert noop.snapshots_removed == 0
    assert noop.activity_events_removed == 0
    assert [event.event_type for event in database.list_activity_events()] == [
        "project.registered"
    ]

    cleared = database.prune_history(keep_activity=0, dry_run=False)
    assert cleared.activity_events_removed == 1
    assert cleared.activity_events_remaining == 1
    assert [event.event_type for event in database.list_activity_events()] == [
        "store.pruned"
    ]


def test_restore_backup_validates_source_guards(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    live = Database(tmp_path / "live.db")
    live.initialize()
    with pytest.raises(FileNotFoundError, match="does not exist"):
        live.restore_backup(tmp_path / "missing.sqlite3")
    with pytest.raises(ValueError, match="must be a file"):
        live.restore_backup(tmp_path)
    with pytest.raises(ValueError, match="pre_restore_backup must be a boolean"):
        live.restore_backup(live.path, pre_restore_backup="yes")  # type: ignore[arg-type]
    with pytest.raises(ValueError, match="must differ"):
        live.restore_backup(live.path)

    backup = tmp_path / "backup.sqlite3"
    live.backup(backup)
    original_limit = database_module.MAX_RESTORE_BYTES
    monkeypatch.setattr(database_module, "MAX_RESTORE_BYTES", 10)
    with pytest.raises(ValueError, match="size limit"):
        live.restore_backup(backup)
    monkeypatch.setattr(database_module, "MAX_RESTORE_BYTES", original_limit)

    invalid = tmp_path / "invalid.sqlite3"
    invalid.write_text("not a sqlite database", encoding="utf-8")
    with pytest.raises(ValueError, match="not a valid SQLite OMNORA database"):
        live.restore_backup(invalid)
    assert list(tmp_path.glob(".*.tmp")) == []

    empty_sqlite = tmp_path / "empty.sqlite3"
    with closing(sqlite3.connect(empty_sqlite)):
        pass
    with pytest.raises(ValueError, match="not a valid SQLite OMNORA database"):
        live.restore_backup(empty_sqlite)

    uninitialized = tmp_path / "uninitialized.sqlite3"
    with closing(sqlite3.connect(uninitialized)) as connection:
        with connection:
            connection.execute(
                """
                CREATE TABLE omnora_metadata (
                    key TEXT PRIMARY KEY,
                    value TEXT NOT NULL
                )
                """
            )
    with pytest.raises(ValueError, match="not an initialized OMNORA database"):
        live.restore_backup(uninitialized)

    newer = tmp_path / "newer.sqlite3"
    shutil.copyfile(backup, newer)
    with closing(sqlite3.connect(newer)) as connection:
        with connection:
            connection.execute(
                "UPDATE omnora_metadata SET value = '999' WHERE key = 'schema_version'"
            )
    with pytest.raises(ValueError, match="newer than supported"):
        live.restore_backup(newer)

    missing_tables = tmp_path / "missing-tables.sqlite3"
    with closing(sqlite3.connect(missing_tables)) as connection:
        with connection:
            connection.execute(
                """
                CREATE TABLE omnora_metadata (
                    key TEXT PRIMARY KEY,
                    value TEXT NOT NULL
                )
                """
            )
            connection.execute(
                "INSERT INTO omnora_metadata (key, value) VALUES ('schema_version', '3')"
            )
    with pytest.raises(ValueError, match="missing required tables"):
        live.restore_backup(missing_tables)


def test_restore_backup_replaces_store_and_preserves_previous_copy(
    tmp_path: Path,
) -> None:
    live = Database(tmp_path / "data" / "live.db")
    live.initialize()
    original = tmp_path / "original"
    _register_project(live, original, "Original")
    backup = tmp_path / "backup.sqlite3"
    live.backup(backup)

    replacement = tmp_path / "replacement"
    _register_project(live, replacement, "Replacement")
    sidecar = Path(f"{live.path}-wal")
    sidecar.write_text("stale", encoding="utf-8")

    restored = live.restore_backup(backup)
    assert restored.source == backup.resolve()
    assert restored.destination == live.path.resolve()
    assert restored.pre_restore_backup is not None
    assert restored.pre_restore_backup.exists()
    assert restored.schema_version == SCHEMA_VERSION
    assert restored.size_bytes == live.path.stat().st_size
    assert restored.restored_at
    assert not sidecar.exists()

    assert [item.name for item in live.list_registered_projects()] == ["Original"]
    events = live.list_activity_events()
    assert events[0].event_type == "store.restored"
    assert events[0].payload == {
        "schema_version": SCHEMA_VERSION,
        "pre_restore_backup": True,
    }
    with closing(sqlite3.connect(restored.pre_restore_backup)) as previous:
        names = {
            str(row[0])
            for row in previous.execute("SELECT name FROM registered_projects")
        }
    assert names == {"Original", "Replacement"}

    pre_restore_files = list(live.path.parent.glob("*.pre-restore-*.bak"))
    assert len(pre_restore_files) == 1
    fresh = tmp_path / "fresh"
    _register_project(live, fresh, "Fresh")
    second = live.restore_backup(backup, pre_restore_backup=False)
    assert second.pre_restore_backup is None
    assert list(live.path.parent.glob("*.pre-restore-*.bak")) == pre_restore_files
    assert [item.name for item in live.list_registered_projects()] == ["Original"]


def test_restore_backup_failure_before_replace_preserves_live_store(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    live = Database(tmp_path / "live.db")
    live.initialize()
    _register_project(live, tmp_path / "kept", "Kept")
    backup = tmp_path / "backup.sqlite3"
    live.backup(backup)
    _register_project(live, tmp_path / "after-backup", "After backup")

    def fail_copy(path: Path) -> Path:
        raise OSError("disk full")

    monkeypatch.setattr(database_module, "_create_pre_restore_copy", fail_copy)
    with pytest.raises(OSError, match="disk full"):
        live.restore_backup(backup)

    assert [item.name for item in live.list_registered_projects()] == [
        "After backup",
        "Kept",
    ]
    assert list(tmp_path.glob(".*.restore-*.tmp")) == []
    assert list(tmp_path.glob("*.pre-restore-*.bak")) == []


def test_restore_backup_creates_missing_store_and_migrates_old_schema(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    legacy = tmp_path / "legacy.sqlite3"
    with closing(sqlite3.connect(legacy)) as connection:
        with connection:
            connection.execute(
                """
                CREATE TABLE omnora_metadata (
                    key TEXT PRIMARY KEY,
                    value TEXT NOT NULL
                )
                """
            )
            connection.execute(
                "INSERT INTO omnora_metadata (key, value) VALUES ('schema_version', '1')"
            )
            connection.execute(
                """
                CREATE TABLE activity_events (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    event_type TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    payload_json TEXT NOT NULL DEFAULT '{}'
                )
                """
            )
            connection.execute(
                """
                INSERT INTO activity_events (event_type, created_at, payload_json)
                VALUES ('legacy.event', '2025-01-01T00:00:00+00:00', '{"ok":true}')
                """
            )

    restored_path = tmp_path / "nested" / "restored.db"
    restored = Database(restored_path)
    report = restored.restore_backup(legacy)
    assert report.pre_restore_backup is None
    assert report.schema_version == SCHEMA_VERSION
    assert restored.schema_version() == SCHEMA_VERSION
    events = restored.list_activity_events()
    assert [event.event_type for event in events] == [
        "store.restored",
        "legacy.event",
    ]
    assert events[1].payload == {"ok": True}

    # Deterministic pre-restore filename collision fallback.
    real_datetime = database_module.datetime

    class FixedDateTime:
        @staticmethod
        def now(tz: Any = None) -> Any:
            return real_datetime(2026, 1, 1, tzinfo=tz)

    monkeypatch.setattr(database_module, "datetime", FixedDateTime)
    existing = restored_path.with_name(
        f"{restored_path.name}.pre-restore-20260101T000000000000Z.bak"
    )
    existing.write_text("occupied", encoding="utf-8")
    collision = database_module._create_pre_restore_copy(restored_path)
    assert collision.name.endswith("-1.bak")
