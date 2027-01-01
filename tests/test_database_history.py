"""Tests for local project snapshot history and schema migrations."""

import json
import sqlite3
from contextlib import closing
from pathlib import Path

import pytest

from omnora.core.database import Database


def test_upgrades_existing_schema_v1_to_v4(tmp_path: Path) -> None:
    database_path = tmp_path / "existing.db"
    with closing(sqlite3.connect(database_path)) as connection:
        with connection:
            connection.execute(
                "CREATE TABLE omnora_metadata (key TEXT PRIMARY KEY, value TEXT NOT NULL)"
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

    database = Database(database_path)
    database.initialize()

    assert database.schema_version() == 4
    with closing(database.connect()) as connection:
        table = connection.execute(
            "SELECT name FROM sqlite_master WHERE type = 'table' "
            "AND name = 'project_snapshots'"
        ).fetchone()
    assert table is not None
    with closing(database.connect()) as connection:
        registered_table = connection.execute(
            "SELECT name FROM sqlite_master WHERE type = 'table' "
            "AND name = 'registered_projects'"
        ).fetchone()
    assert registered_table is not None
    with closing(database.connect()) as connection:
        activity_index = connection.execute(
            "SELECT name FROM sqlite_master WHERE type = 'index' "
            "AND name = 'idx_activity_events_type_id'"
        ).fetchone()
    assert activity_index is not None


def test_saves_and_lists_project_snapshots(tmp_path: Path) -> None:
    database = Database(tmp_path / "omnora.db")
    database.initialize()
    project = tmp_path / "sample-project"
    project.mkdir()
    report = json.dumps({"findings": [], "source_files": 3})

    first_id = database.save_project_snapshot(project, report)
    second_id = database.save_project_snapshot(project, report)
    snapshots = database.list_project_snapshots(project)

    assert first_id < second_id
    assert len(snapshots) == 2
    assert snapshots[0].snapshot_id == second_id
    assert snapshots[0].project_path == str(project.resolve())
    assert json.loads(snapshots[0].report_json)["source_files"] == 3


def test_history_requires_initialization_and_valid_json(tmp_path: Path) -> None:
    database = Database(tmp_path / "not-initialized.db")
    with pytest.raises(RuntimeError, match="omnora init"):
        database.save_project_snapshot(tmp_path, "{}")

    database.initialize()
    with pytest.raises(ValueError, match="valid JSON"):
        database.save_project_snapshot(tmp_path, "not-json")
    with pytest.raises(ValueError, match="between 1 and 1000"):
        database.list_project_snapshots(tmp_path, limit=0)
def test_snapshot_payloads_are_bounded_json_objects(tmp_path: Path) -> None:
    database = Database(tmp_path / "omnora.db")
    database.initialize()

    with pytest.raises(ValueError, match="JSON object"):
        database.save_project_snapshot(tmp_path, "[]")
    with pytest.raises(ValueError, match="valid JSON"):
        database.save_project_snapshot(tmp_path, '{"value": NaN}')
    with pytest.raises(ValueError, match="size limit"):
        database.save_project_snapshot(
            tmp_path,
            '{"value":"' + ("x" * 10_000_000) + '"}',
        )
def test_snapshot_history_has_an_aggregate_read_budget(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    database = Database(tmp_path / "omnora.db")
    database.initialize()
    project = tmp_path / "project"
    project.mkdir()

    first_id = database.save_project_snapshot(project, '{"id":1}')
    second_id = database.save_project_snapshot(project, '{"id":2}')
    third_id = database.save_project_snapshot(project, '{"id":3}')

    monkeypatch.setattr("omnora.core.database.MAX_SNAPSHOT_HISTORY_BYTES", 16)
    snapshots = database.list_project_snapshots(project, limit=10)

    assert [item.snapshot_id for item in snapshots] == [third_id, second_id]
    assert first_id not in {item.snapshot_id for item in snapshots}

