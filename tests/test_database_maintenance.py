"""Tests for local store activity, integrity, backup, export, and import."""

from __future__ import annotations

import json
import sqlite3
from contextlib import closing
from pathlib import Path
from typing import Any

import pytest

from omnora.core import database as database_module
from omnora.core.database import (
    EXPORT_FORMAT,
    EXPORT_FORMAT_VERSION,
    SCHEMA_VERSION,
    Database,
    _decode_activity_payload,
    _encode_activity_payload,
    _paths_identical,
    _write_atomic,
)


def _export_bundle(**overrides: Any) -> dict[str, Any]:
    bundle: dict[str, Any] = {
        "format": EXPORT_FORMAT,
        "format_version": EXPORT_FORMAT_VERSION,
        "schema_version": SCHEMA_VERSION,
        "exported_at": "2026-01-01T00:00:00+00:00",
        "registered_projects": [],
        "project_snapshots": [],
        "activity_events": [],
    }
    bundle.update(overrides)
    return bundle


def _write_bundle(path: Path, bundle: object) -> Path:
    path.write_text(json.dumps(bundle), encoding="utf-8")
    return path


def test_activity_events_are_recorded_for_lifecycle_actions(tmp_path: Path) -> None:
    database = Database(tmp_path / "omnora.db")
    database.initialize()
    project = tmp_path / "project"
    project.mkdir()

    registered = database.register_project(project, name="Demo")
    snapshot_id = database.save_project_snapshot(project, '{"source_files": 1}')
    assert database.remove_registered_project(registered.project_id) is True

    events = database.list_activity_events()
    assert [event.event_type for event in events] == [
        "project.unregistered",
        "snapshot.saved",
        "project.registered",
    ]
    assert events[0].payload == {"project_id": registered.project_id}
    assert events[1].payload == {"snapshot_id": snapshot_id}
    assert events[2].payload == {"project_id": registered.project_id}
    assert all(event.created_at for event in events)

    filtered = database.list_activity_events(event_type="snapshot.saved", limit=5)
    assert [event.event_type for event in filtered] == ["snapshot.saved"]
    assert database.list_activity_events(event_type="missing") == ()


def test_activity_event_validation_and_payload_decoding(tmp_path: Path) -> None:
    database = Database(tmp_path / "omnora.db")
    with pytest.raises(RuntimeError, match="omnora init"):
        database.list_activity_events()

    database.initialize()
    for bad_limit in (0, 1_001, True):
        with pytest.raises(ValueError, match="between 1 and 1000"):
            database.list_activity_events(limit=bad_limit)
    for bad_type in ("", "   ", 123):
        with pytest.raises(ValueError, match="non-empty string"):
            database.list_activity_events(event_type=bad_type)  # type: ignore[arg-type]

    with closing(database.connect()) as connection:
        with connection:
            connection.execute(
                """
                INSERT INTO activity_events (event_type, created_at, payload_json)
                VALUES ('malformed.json', '2026-01-01', 'not-json')
                """
            )
            connection.execute(
                """
                INSERT INTO activity_events (event_type, created_at, payload_json)
                VALUES ('malformed.list', '2026-01-01', '[]')
                """
            )
    events = database.list_activity_events(event_type="malformed.json")
    assert events[0].payload == {}
    events = database.list_activity_events(event_type="malformed.list")
    assert events[0].payload == {}

    assert _decode_activity_payload(None) == {}
    assert _decode_activity_payload(123) == {}


def test_activity_payload_helpers_validate_inputs() -> None:
    assert _encode_activity_payload({"value": 1}) == '{"value":1}'
    with pytest.raises(ValueError, match="JSON object"):
        _encode_activity_payload([])
    with pytest.raises(ValueError, match="JSON-serializable"):
        _encode_activity_payload({"value": object()})


def test_paths_identical_falls_back_when_samefile_is_unavailable(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def unavailable(first: Path, second: Path) -> bool:
        raise OSError("unsupported")

    monkeypatch.setattr(database_module.os.path, "samefile", unavailable)
    assert _paths_identical(Path("first.db"), Path("first.db")) is True
    assert _paths_identical(Path("first.db"), Path("second.db")) is False


def test_integrity_check_reports_healthy_uninitialized_and_corrupt_files(
    tmp_path: Path,
) -> None:
    missing = Database(tmp_path / "missing.db")
    with pytest.raises(RuntimeError, match="does not exist"):
        missing.integrity_check()

    uninitialized_path = tmp_path / "uninitialized.db"
    with closing(sqlite3.connect(uninitialized_path)):
        pass
    uninitialized = Database(uninitialized_path).integrity_check()
    assert uninitialized.ok is False
    assert uninitialized.schema_version == 0
    assert uninitialized.messages == (
        "Local database is not initialized; run 'omnora init' first.",
    )

    database = Database(tmp_path / "healthy.db")
    database.initialize()
    healthy = database.integrity_check()
    assert healthy.ok is True
    assert healthy.schema_version == SCHEMA_VERSION
    assert healthy.messages == ()
    assert healthy.foreign_key_violations == 0
    assert healthy.size_bytes > 0

    corrupt_path = tmp_path / "corrupt.db"
    corrupt_path.write_text("this is not a sqlite database", encoding="utf-8")
    corrupt = Database(corrupt_path).integrity_check()
    assert corrupt.ok is False
    assert corrupt.schema_version == 0
    assert corrupt.messages
    assert corrupt.size_bytes == corrupt_path.stat().st_size


def test_backup_creates_verified_copy_and_records_activity(tmp_path: Path) -> None:
    database = Database(tmp_path / "omnora.db")
    project = tmp_path / "project"
    project.mkdir()
    with pytest.raises(RuntimeError, match="omnora init"):
        database.backup(tmp_path / "early.sqlite3")

    database.initialize()
    database.register_project(project)
    destination = tmp_path / "backup.sqlite3"

    report = database.backup(destination)
    assert report.source == database.path.resolve()
    assert report.destination == destination.resolve()
    assert report.size_bytes == destination.stat().st_size
    assert report.schema_version == SCHEMA_VERSION
    assert report.created_at
    assert [event.event_type for event in database.list_activity_events()] == [
        "store.backed_up",
        "project.registered",
    ]

    with closing(sqlite3.connect(destination)) as backup_connection:
        row = backup_connection.execute(
            "SELECT name FROM registered_projects"
        ).fetchone()
    assert row == ("project",)

    with pytest.raises(FileExistsError, match="overwrite=True"):
        database.backup(destination)
    overwritten = database.backup(destination, overwrite=True)
    assert overwritten.destination == destination.resolve()


def test_backup_destination_guards(tmp_path: Path) -> None:
    database = Database(tmp_path / "data" / "omnora.db")
    database.initialize()
    (tmp_path / "directory").mkdir()

    with pytest.raises(ValueError, match="must be a file path"):
        database.backup(tmp_path / "directory")
    with pytest.raises(ValueError, match="directory does not exist"):
        database.backup(tmp_path / "missing" / "backup.sqlite3")
    with pytest.raises(ValueError, match="must differ"):
        database.backup(database.path)


def test_backup_verification_failure_cleans_up_temp_file(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    database = Database(tmp_path / "omnora.db")
    database.initialize()
    destination = tmp_path / "backup.sqlite3"
    real_connect = sqlite3.connect
    temp_calls = 0

    class FakeResult:
        def fetchall(self) -> list[tuple[str]]:
            return [("corrupt",)]

        def fetchmany(self, size: int) -> list[tuple[str]]:
            return []

    class FakeCheck:
        def execute(self, query: str) -> FakeResult:
            return FakeResult()

        def close(self) -> None:
            pass

    def fake_connect(target: object, *args: Any, **kwargs: Any) -> Any:
        nonlocal temp_calls
        if str(target).endswith(".tmp"):
            temp_calls += 1
            if temp_calls == 2:
                return FakeCheck()
        return real_connect(target, *args, **kwargs)

    monkeypatch.setattr(database_module.sqlite3, "connect", fake_connect)
    with pytest.raises(RuntimeError, match="Backup verification failed"):
        database.backup(destination)
    assert not destination.exists()
    assert list(tmp_path.glob("*.tmp")) == []


def test_backup_verification_failure_reports_foreign_key_violations(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    database = Database(tmp_path / "omnora.db")
    database.initialize()
    destination = tmp_path / "backup.sqlite3"
    real_connect = sqlite3.connect
    temp_calls = 0

    class FakeResult:
        def __init__(self, rows: list[tuple[str]]) -> None:
            self._rows = rows

        def fetchall(self) -> list[tuple[str]]:
            return self._rows

        def fetchmany(self, size: int) -> list[tuple[str]]:
            return self._rows

    class FakeCheck:
        def execute(self, query: str) -> FakeResult:
            if "foreign_key_check" in query:
                return FakeResult([("violation",)])
            return FakeResult([("ok",)])

        def close(self) -> None:
            pass

    def fake_connect(target: object, *args: Any, **kwargs: Any) -> Any:
        nonlocal temp_calls
        if str(target).endswith(".tmp"):
            temp_calls += 1
            if temp_calls == 2:
                return FakeCheck()
        return real_connect(target, *args, **kwargs)

    monkeypatch.setattr(database_module.sqlite3, "connect", fake_connect)
    with pytest.raises(RuntimeError, match="foreign key violation"):
        database.backup(destination)
    assert not destination.exists()


def test_export_serialization_failure_is_reported(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    database = Database(tmp_path / "omnora.db")
    database.initialize()
    destination = tmp_path / "export.json"

    def broken_dumps(*args: Any, **kwargs: Any) -> str:
        raise ValueError("cannot encode")

    monkeypatch.setattr(database_module.json, "dumps", broken_dumps)
    with pytest.raises(ValueError, match="could not be serialized"):
        database.export_data(destination)
    assert not destination.exists()


def test_export_and_import_round_trip_merges_without_duplicates(tmp_path: Path) -> None:
    source = Database(tmp_path / "source.db")
    source.initialize()
    project = tmp_path / "project"
    project.mkdir()
    source.register_project(project, name="Source Project")
    source.save_project_snapshot(project, '{"source_files": 2}')
    export_path = tmp_path / "export.json"

    export_report = source.export_data(export_path)
    assert export_report.source == source.path.resolve()
    assert export_report.destination == export_path.resolve()
    assert export_report.size_bytes == export_path.stat().st_size
    assert export_report.schema_version == SCHEMA_VERSION
    assert export_report.registered_projects == 1
    assert export_report.project_snapshots == 1
    assert export_report.activity_events == 2
    assert export_report.exported_at

    bundle = json.loads(export_path.read_text(encoding="utf-8"))
    assert bundle["format"] == EXPORT_FORMAT
    assert bundle["format_version"] == EXPORT_FORMAT_VERSION
    assert bundle["schema_version"] == SCHEMA_VERSION
    assert len(bundle["registered_projects"]) == 1
    assert len(bundle["project_snapshots"]) == 1
    assert len(bundle["activity_events"]) == 2
    assert "store.exported" in {
        event.event_type for event in source.list_activity_events()
    }

    target = Database(tmp_path / "target.db")
    target.initialize()
    imported = target.import_data(export_path)
    assert imported.source == export_path.resolve()
    assert imported.registered_projects_added == 1
    assert imported.registered_projects_skipped == 0
    assert imported.project_snapshots_added == 1
    assert imported.project_snapshots_skipped == 0
    assert imported.activity_events_added == 2
    assert imported.activity_events_skipped == 0

    projects = target.list_registered_projects()
    assert [(item.name, item.project_path) for item in projects] == [
        ("Source Project", str(project.resolve()))
    ]
    snapshots = target.list_project_snapshots(project)
    assert [item.report_json for item in snapshots] == ['{"source_files": 2}']
    assert {
        event.event_type for event in target.list_activity_events()
    } == {"project.registered", "snapshot.saved", "store.imported"}

    repeated = target.import_data(export_path)
    assert repeated.registered_projects_added == 0
    assert repeated.registered_projects_skipped == 1
    assert repeated.project_snapshots_added == 0
    assert repeated.project_snapshots_skipped == 1
    assert repeated.activity_events_added == 0
    assert repeated.activity_events_skipped == 2


def test_export_destination_guards_and_size_limits(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    database = Database(tmp_path / "data" / "omnora.db")
    destination = tmp_path / "export.json"
    before_init = tmp_path / "early.json"
    with pytest.raises(RuntimeError, match="omnora init"):
        database.export_data(before_init)

    database.initialize()
    (tmp_path / "directory").mkdir()
    with pytest.raises(ValueError, match="must be a file path"):
        database.export_data(tmp_path / "directory")
    with pytest.raises(ValueError, match="directory does not exist"):
        database.export_data(tmp_path / "missing" / "export.json")
    with pytest.raises(ValueError, match="must differ"):
        database.export_data(database.path)

    destination.write_text("existing", encoding="utf-8")
    with pytest.raises(FileExistsError, match="overwrite=True"):
        database.export_data(destination)
    report = database.export_data(destination, overwrite=True)
    assert report.destination == destination.resolve()
    assert json.loads(destination.read_text(encoding="utf-8"))["format"] == EXPORT_FORMAT

    monkeypatch.setattr(database_module, "MAX_EXPORT_BYTES", 10)
    empty_database = Database(tmp_path / "empty.db")
    empty_database.initialize()
    with pytest.raises(ValueError, match="size limit"):
        empty_database.export_data(tmp_path / "empty.json")

    project = tmp_path / "project"
    project.mkdir()
    database.register_project(project, name="A very long project name")
    with pytest.raises(ValueError, match="size limit"):
        database.export_data(tmp_path / "limited.json")


def test_atomic_write_refuses_existing_destination(tmp_path: Path) -> None:
    destination = tmp_path / "existing.bin"
    destination.write_bytes(b"old")
    with pytest.raises(FileExistsError, match="Export destination already exists"):
        _write_atomic(destination, b"new", overwrite=False)
    assert destination.read_bytes() == b"old"
    assert list(tmp_path.glob("*.tmp")) == []


@pytest.mark.parametrize(
    ("content", "message"),
    [
        (b"\xff", "valid UTF-8 JSON"),
        (b"not json", "valid UTF-8 JSON"),
        (b'{"value": NaN}', "valid UTF-8 JSON"),
        (b"[]", "JSON object at its root"),
        (b'"text"', "JSON object at its root"),
    ],
)
def test_import_rejects_malformed_json(
    tmp_path: Path, content: bytes, message: str
) -> None:
    database = Database(tmp_path / "omnora.db")
    database.initialize()
    source = tmp_path / "bad.json"
    source.write_bytes(content)
    with pytest.raises(ValueError, match=message):
        database.import_data(source)


def test_import_source_guards(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    database = Database(tmp_path / "omnora.db")
    source = _write_bundle(tmp_path / "bundle.json", _export_bundle())
    with pytest.raises(RuntimeError, match="omnora init"):
        database.import_data(source)

    database.initialize()
    with pytest.raises(FileNotFoundError, match="does not exist"):
        database.import_data(tmp_path / "missing.json")
    with pytest.raises(ValueError, match="must be a file"):
        database.import_data(tmp_path)

    monkeypatch.setattr(database_module, "MAX_EXPORT_BYTES", 20)
    with pytest.raises(ValueError, match="size limit"):
        database.import_data(source)

    monkeypatch.setattr(database_module, "MAX_EXPORT_BYTES", 50_000_000)

    def broken_open(self: Path, *args: Any, **kwargs: Any) -> Any:
        raise OSError("read failed")

    monkeypatch.setattr(Path, "open", broken_open)
    with pytest.raises(ValueError, match="Unable to read import source"):
        database.import_data(source)


def test_import_rejects_invalid_bundle_headers(tmp_path: Path) -> None:
    database = Database(tmp_path / "omnora.db")
    database.initialize()

    cases: list[tuple[dict[str, Any], str]] = [
        (_export_bundle(format="other"), "Unsupported OMNORA export format"),
        (
            _export_bundle(format_version=EXPORT_FORMAT_VERSION + 1),
            "Unsupported OMNORA export format",
        ),
        (_export_bundle(schema_version=True), "Unsupported export schema version"),
        (_export_bundle(schema_version="4"), "Unsupported export schema version"),
        (_export_bundle(schema_version=0), "Unsupported export schema version"),
        (_export_bundle(schema_version=SCHEMA_VERSION + 1), "newer OMNORA schema"),
        (
            _export_bundle(registered_projects="not a list"),
            "missing required record lists",
        ),
        (
            _export_bundle(project_snapshots=None),
            "missing required record lists",
        ),
        (
            _export_bundle(activity_events={}),
            "missing required record lists",
        ),
    ]
    for index, (bundle, message) in enumerate(cases):
        source = _write_bundle(tmp_path / f"bad-header-{index}.json", bundle)
        with pytest.raises(ValueError, match=message):
            database.import_data(source)


def test_import_rejects_invalid_records_without_partial_changes(
    tmp_path: Path,
) -> None:
    database = Database(tmp_path / "omnora.db")
    database.initialize()
    valid_project = {
        "name": "Valid",
        "project_path": str(tmp_path / "valid"),
        "created_at": "2026-01-01T00:00:00+00:00",
    }
    cases: list[tuple[dict[str, Any], str]] = [
        (_export_bundle(registered_projects=["not a record"]), "project record"),
        (
            _export_bundle(
                registered_projects=[{**valid_project, "name": "   "}]
            ),
            "project name",
        ),
        (
            _export_bundle(
                registered_projects=[{**valid_project, "name": "x" * 1_001}]
            ),
            "project name",
        ),
        (
            _export_bundle(
                registered_projects=[{**valid_project, "project_path": ""}]
            ),
            "project path",
        ),
        (
            _export_bundle(
                registered_projects=[
                    {
                        **valid_project,
                        "project_path": "/" + ("x" * 4_096),
                    }
                ]
            ),
            "project path",
        ),
        (
            _export_bundle(
                registered_projects=[{**valid_project, "created_at": " "}]
            ),
            "project timestamp",
        ),
        (
            _export_bundle(project_snapshots=["not a record"]),
            "snapshot record",
        ),
        (
            _export_bundle(
                project_snapshots=[
                    {
                        "project_path": "",
                        "created_at": "2026-01-01",
                        "report_json": "{}",
                    }
                ]
            ),
            "snapshot path",
        ),
        (
            _export_bundle(
                project_snapshots=[
                    {
                        "project_path": "/" + ("x" * 4_096),
                        "created_at": "2026-01-01",
                        "report_json": "{}",
                    }
                ]
            ),
            "snapshot path",
        ),
        (
            _export_bundle(
                project_snapshots=[
                    {
                        "project_path": "/tmp/project",
                        "created_at": " ",
                        "report_json": "{}",
                    }
                ]
            ),
            "snapshot timestamp",
        ),
        (
            _export_bundle(
                project_snapshots=[
                    {
                        "project_path": "/tmp/project",
                        "created_at": "2026-01-01",
                        "report_json": "[]",
                    }
                ]
            ),
            "snapshot report",
        ),
        (
            _export_bundle(
                activity_events=[
                    {"event_type": "", "created_at": "2026-01-01", "payload": {}}
                ]
            ),
            "activity event type",
        ),
        (
            _export_bundle(
                activity_events=[
                    {"event_type": "x", "created_at": "", "payload": {}}
                ]
            ),
            "activity timestamp",
        ),
        (
            _export_bundle(
                activity_events=[
                    {"event_type": "x", "created_at": "2026-01-01", "payload": []}
                ]
            ),
            "activity payload",
        ),
        (_export_bundle(activity_events=["not a record"]), "activity record"),
    ]
    for index, (bundle, message) in enumerate(cases):
        source = _write_bundle(tmp_path / f"bad-record-{index}.json", bundle)
        with pytest.raises(ValueError, match=message):
            database.import_data(source)
    assert database.list_registered_projects() == ()

    partial = _export_bundle(
        registered_projects=[
            valid_project,
            {**valid_project, "name": ""},
        ]
    )
    with pytest.raises(ValueError, match="project name"):
        database.import_data(_write_bundle(tmp_path / "partial.json", partial))
    assert database.list_registered_projects() == ()
