"""Local SQLite storage with explicit, version-aware initialization."""

from __future__ import annotations

import json
import os
import shutil
import sqlite3
import tempfile
from collections.abc import Iterator
from contextlib import closing, contextmanager
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path

SCHEMA_VERSION = 4
MAX_SNAPSHOT_JSON_BYTES = 10_000_000
MAX_SNAPSHOT_HISTORY_BYTES = 50_000_000
MAX_EXPORT_BYTES = 50_000_000
MAX_RESTORE_BYTES = 512 * 1024 * 1024
MAX_RETENTION_RECORDS = 100_000
MAX_RETENTION_DAYS = 36_500
MAX_IMPORTED_NAME_LENGTH = 1_000
MAX_IMPORTED_PATH_LENGTH = 4_096
MAX_INTEGRITY_MESSAGES = 100
EXPORT_FORMAT = "omnora.local-export"
EXPORT_FORMAT_VERSION = 1


@dataclass(frozen=True, slots=True)
class ProjectSnapshot:
    """A saved local project-health report."""
    snapshot_id: int
    project_path: str
    created_at: str
    report_json: str


@dataclass(frozen=True, slots=True)
class RegisteredProject:
    """Metadata for a project registered in the local OMNORA installation."""
    project_id: int
    name: str
    project_path: str
    created_at: str


@dataclass(frozen=True, slots=True)
class ActivityEvent:
    """A recorded local store activity event."""

    event_id: int
    event_type: str
    created_at: str
    payload: dict[str, object]


@dataclass(frozen=True, slots=True)
class IntegrityReport:
    """Result of SQLite integrity and foreign-key checks."""

    ok: bool
    schema_version: int
    messages: tuple[str, ...]
    foreign_key_violations: int
    size_bytes: int


@dataclass(frozen=True, slots=True)
class BackupReport:
    """Result of a verified local SQLite backup."""

    source: Path
    destination: Path
    size_bytes: int
    schema_version: int
    created_at: str


@dataclass(frozen=True, slots=True)
class ExportReport:
    """Result of writing a local JSON data export."""

    source: Path
    destination: Path
    size_bytes: int
    schema_version: int
    registered_projects: int
    project_snapshots: int
    activity_events: int
    exported_at: str


@dataclass(frozen=True, slots=True)
class ImportReport:
    """Summary of merging a local JSON data export."""

    source: Path
    registered_projects_added: int
    registered_projects_skipped: int
    project_snapshots_added: int
    project_snapshots_skipped: int
    activity_events_added: int
    activity_events_skipped: int


@dataclass(frozen=True, slots=True)
class PruneReport:
    """Preview or result of trimming local snapshots and activity records."""

    dry_run: bool
    cutoff: str | None
    snapshots_removed: int
    snapshots_remaining: int
    activity_events_removed: int
    activity_events_remaining: int


@dataclass(frozen=True, slots=True)
class RestoreReport:
    """Result of replacing the local store with a verified backup."""

    source: Path
    destination: Path
    pre_restore_backup: Path | None
    schema_version: int
    size_bytes: int
    restored_at: str


def _validate_snapshot_report(report_json: object) -> str:
    if not isinstance(report_json, str):
        raise ValueError("Snapshot report must be a JSON object encoded as text.")
    if len(report_json) > MAX_SNAPSHOT_JSON_BYTES:
        raise ValueError(
            f"Snapshot report exceeds the {MAX_SNAPSHOT_JSON_BYTES}-byte size limit."
        )
    try:
        encoded_report = report_json.encode("utf-8")
    except UnicodeEncodeError as exc:
        raise ValueError("Snapshot report must be valid UTF-8 JSON.") from exc
    if len(encoded_report) > MAX_SNAPSHOT_JSON_BYTES:
        raise ValueError(
            f"Snapshot report exceeds the {MAX_SNAPSHOT_JSON_BYTES}-byte size limit."
        )

    def reject_non_finite(value: str) -> None:
        raise ValueError(f"Snapshot report contains unsupported JSON value: {value}")

    try:
        parsed_report = json.loads(report_json, parse_constant=reject_non_finite)
    except (json.JSONDecodeError, ValueError, RecursionError) as exc:
        raise ValueError("Snapshot report must be valid JSON.") from exc
    if not isinstance(parsed_report, dict):
        raise ValueError("Snapshot report must contain a JSON object at its root.")
    return report_json


def _encode_activity_payload(payload: object) -> str:
    if not isinstance(payload, dict):
        raise ValueError("Activity payload must be a JSON object.")
    try:
        return json.dumps(
            payload,
            sort_keys=True,
            separators=(",", ":"),
            ensure_ascii=False,
            allow_nan=False,
        )
    except (TypeError, ValueError, RecursionError) as exc:
        raise ValueError("Activity payload must be JSON-serializable.") from exc


def _decode_activity_payload(payload_json: object) -> dict[str, object]:
    if not isinstance(payload_json, str):
        return {}
    try:
        parsed = json.loads(payload_json)
    except (json.JSONDecodeError, ValueError, RecursionError):
        return {}
    return parsed if isinstance(parsed, dict) else {}


def _record_activity(
    connection: sqlite3.Connection,
    event_type: str,
    payload: dict[str, object],
) -> None:
    connection.execute(
        """
        INSERT INTO activity_events (event_type, created_at, payload_json)
        VALUES (?, ?, ?)
        """,
        (event_type, datetime.now(UTC).isoformat(), _encode_activity_payload(payload)),
    )


def _paths_identical(first: Path, second: Path) -> bool:
    try:
        return os.path.samefile(first, second)
    except OSError:
        return os.path.normcase(str(first.resolve())) == os.path.normcase(
            str(second.resolve())
        )


def _prepare_destination(
    source: Path,
    destination: Path | str,
    *,
    overwrite: bool,
    label: str,
) -> Path:
    resolved_source = source.expanduser()
    selected = Path(destination).expanduser()
    if selected.exists() and selected.is_dir():
        raise ValueError(f"{label} destination must be a file path.")
    if not selected.parent.is_dir():
        raise ValueError(f"{label} destination directory does not exist.")
    if _paths_identical(resolved_source, selected):
        raise ValueError(f"{label} destination must differ from the local database.")
    if selected.exists() and not overwrite:
        raise FileExistsError(
            f"{label} destination already exists; pass overwrite=True to replace it."
        )
    return selected


def _validate_sqlite_store(path: Path, *, description: str) -> int:
    """Verify that a SQLite file is a supported, healthy OMNORA store."""
    try:
        with closing(sqlite3.connect(path)) as connection:
            raw_messages = [
                str(row[0])
                for row in connection.execute(
                    f"PRAGMA integrity_check({MAX_INTEGRITY_MESSAGES})"
                ).fetchall()
            ]
            foreign_key_rows = connection.execute(
                "PRAGMA foreign_key_check"
            ).fetchmany(MAX_INTEGRITY_MESSAGES)
            version_row = connection.execute(
                "SELECT value FROM omnora_metadata WHERE key = 'schema_version'"
            ).fetchone()
            schema_version = int(version_row[0]) if version_row else 0
            tables = {
                str(row[0])
                for row in connection.execute(
                    "SELECT name FROM sqlite_master WHERE type = 'table'"
                ).fetchall()
            }
    except (sqlite3.DatabaseError, TypeError, ValueError) as exc:
        raise ValueError(f"{description} is not a valid SQLite OMNORA database.") from exc

    if schema_version < 1:
        raise ValueError(f"{description} is not an initialized OMNORA database.")
    if schema_version > SCHEMA_VERSION:
        raise ValueError(
            f"{description} uses schema version {schema_version}, newer than supported "
            f"schema {SCHEMA_VERSION}; upgrade OMNORA first."
        )
    if raw_messages != ["ok"] or foreign_key_rows:
        detail = "; ".join(raw_messages) if raw_messages != ["ok"] else "ok"
        if foreign_key_rows:
            detail = f"{detail}; {len(foreign_key_rows)} foreign key violation(s)"
        raise ValueError(f"{description} failed integrity verification: {detail}")

    required_tables = {"omnora_metadata", "activity_events"}
    if schema_version >= 2:
        required_tables.add("project_snapshots")
    if schema_version >= 3:
        required_tables.add("registered_projects")
    missing_tables = sorted(required_tables - tables)
    if missing_tables:
        raise ValueError(
            f"{description} is missing required tables: {', '.join(missing_tables)}."
        )
    return schema_version


def _copy_restore_source(source: Path, destination_directory: Path) -> Path:
    """Copy a restore source into a bounded temporary file beside the store."""
    descriptor, temp_name = tempfile.mkstemp(
        prefix=f".{source.name}.restore-",
        suffix=".tmp",
        dir=destination_directory,
    )
    os.close(descriptor)
    temp_path = Path(temp_name)
    try:
        with source.open("rb") as source_stream, temp_path.open("wb") as target_stream:
            remaining = MAX_RESTORE_BYTES + 1
            while True:
                chunk = source_stream.read(min(1_048_576, remaining))
                if not chunk:
                    break
                target_stream.write(chunk)
                remaining -= len(chunk)
                if remaining <= 0:
                    raise ValueError(
                        f"Restore source exceeds the {MAX_RESTORE_BYTES}-byte size limit."
                    )
        if os.name != "nt":
            os.chmod(temp_path, 0o600)
        return temp_path
    except BaseException:
        temp_path.unlink(missing_ok=True)
        raise


def _create_pre_restore_copy(database_path: Path) -> Path:
    """Preserve the current local store before replacing it."""
    timestamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%S%fZ")
    candidate = database_path.with_name(
        f"{database_path.name}.pre-restore-{timestamp}.bak"
    )
    counter = 1
    while candidate.exists():
        candidate = database_path.with_name(
            f"{database_path.name}.pre-restore-{timestamp}-{counter}.bak"
        )
        counter += 1
    descriptor, temp_name = tempfile.mkstemp(
        prefix=f".{candidate.name}.",
        suffix=".tmp",
        dir=database_path.parent,
    )
    os.close(descriptor)
    temp_path = Path(temp_name)
    try:
        shutil.copyfile(database_path, temp_path)
        if os.name != "nt":
            os.chmod(temp_path, 0o600)
        os.replace(temp_path, candidate)
    except BaseException:
        temp_path.unlink(missing_ok=True)
        raise
    return candidate


def _write_atomic(destination: Path, data: bytes, *, overwrite: bool) -> None:
    descriptor, temp_name = tempfile.mkstemp(
        prefix=f".{destination.name}.",
        suffix=".tmp",
        dir=destination.parent,
    )
    temp_path = Path(temp_name)
    try:
        with os.fdopen(descriptor, "wb") as stream:
            stream.write(data)
        if destination.exists() and not overwrite:
            raise FileExistsError(
                "Export destination already exists; pass overwrite=True to replace it."
            )
        os.replace(temp_path, destination)
    except BaseException:
        temp_path.unlink(missing_ok=True)
        raise


class Database:
    """A lightweight SQLite database owned by one OMNORA installation."""

    def __init__(self, path: Path | str) -> None:
        self.path = Path(path).expanduser()

    def connect(self) -> sqlite3.Connection:
        """Open a connection with safe, predictable SQLite settings."""
        self.path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        if os.name != "nt":
            if not self.path.exists():
                try:
                    descriptor = os.open(
                        self.path,
                        os.O_CREAT | os.O_EXCL | os.O_WRONLY,
                        0o600,
                    )
                except FileExistsError:
                    pass
                else:
                    os.close(descriptor)
            else:
                os.chmod(self.path, 0o600)

        connection = sqlite3.connect(self.path, timeout=10.0)
        if os.name != "nt":
            try:
                os.chmod(self.path, 0o600)
            except OSError:
                connection.close()
                raise
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys = ON")
        connection.execute("PRAGMA busy_timeout = 10000")
        return connection

    @contextmanager
    def _connection(self) -> Iterator[sqlite3.Connection]:
        """Provide a transaction-scoped connection that is always closed."""
        connection = self.connect()
        try:
            with connection:
                yield connection
        finally:
            connection.close()

    @staticmethod
    def _read_schema_version(connection: sqlite3.Connection) -> int:
        row = connection.execute(
            "SELECT value FROM omnora_metadata WHERE key = 'schema_version'"
        ).fetchone()
        return int(row["value"]) if row else 0

    def initialize(self) -> None:
        """Create or upgrade the local schema without downgrading newer data."""
        with self._connection() as connection:
            connection.execute(
                """
                CREATE TABLE IF NOT EXISTS omnora_metadata (
                    key TEXT PRIMARY KEY,
                    value TEXT NOT NULL
                )
                """
            )
            current_version = self._read_schema_version(connection)
            if current_version > SCHEMA_VERSION:
                raise RuntimeError(
                    f"Database schema {current_version} is newer than supported "
                    f"schema {SCHEMA_VERSION}; refusing to downgrade."
                )

            if current_version < 1:
                connection.execute(
                    """
                    CREATE TABLE IF NOT EXISTS activity_events (
                        id INTEGER PRIMARY KEY AUTOINCREMENT,
                        event_type TEXT NOT NULL,
                        created_at TEXT NOT NULL,
                        payload_json TEXT NOT NULL DEFAULT '{}'
                    )
                    """
                )
                current_version = 1

            if current_version < 2:
                connection.execute(
                    """
                    CREATE TABLE IF NOT EXISTS project_snapshots (
                        id INTEGER PRIMARY KEY AUTOINCREMENT,
                        project_path TEXT NOT NULL,
                        created_at TEXT NOT NULL,
                        report_json TEXT NOT NULL
                    )
                    """
                )
                connection.execute(
                    """
                    CREATE INDEX IF NOT EXISTS idx_project_snapshots_path_id
                    ON project_snapshots(project_path, id DESC)
                    """
                )
                current_version = 2

            if current_version < 3:
                connection.execute(
                    """
                    CREATE TABLE IF NOT EXISTS registered_projects (
                        id INTEGER PRIMARY KEY AUTOINCREMENT,
                        name TEXT NOT NULL,
                        project_path TEXT NOT NULL,
                        path_key TEXT NOT NULL UNIQUE,
                        created_at TEXT NOT NULL
                    )
                    """
                )
                connection.execute(
                    """
                    CREATE INDEX IF NOT EXISTS idx_registered_projects_name
                    ON registered_projects(name COLLATE NOCASE, id)
                    """
                )
                current_version = 3

            if current_version < 4:
                connection.execute(
                    """
                    CREATE INDEX IF NOT EXISTS idx_activity_events_type_id
                    ON activity_events(event_type, id DESC)
                    """
                )
                current_version = 4

            connection.execute(
                """
                INSERT INTO omnora_metadata (key, value)
                VALUES ('schema_version', ?)
                ON CONFLICT(key) DO UPDATE SET value = excluded.value
                """,
                (str(current_version),),
            )

    def schema_version(self) -> int:
        """Return the stored schema version, or zero before initialization."""
        if not self.path.exists():
            return 0
        with self._connection() as connection:
            return self._read_schema_version(connection)

    def _require_schema(self, version: int, feature: str) -> None:
        if self.schema_version() < version:
            raise RuntimeError(
                f"{feature} is not initialized; run 'omnora init' first."
            )

    def register_project(
        self,
        project_path: Path | str,
        *,
        name: str | None = None,
    ) -> RegisteredProject:
        """Register an existing directory without reading or changing its contents."""
        self._require_schema(3, "Project registration")
        supplied_path = Path(project_path).expanduser()
        if ".." in supplied_path.parts:
            raise ValueError("Project path must not contain parent-directory segments.")
        try:
            if not supplied_path.is_dir():
                raise ValueError("Project path must be an existing directory.")
            normalized_path = str(supplied_path.resolve(strict=True))
        except (OSError, RuntimeError) as exc:
            raise ValueError("Project path must be an existing directory.") from exc

        selected_name = supplied_path.name if name is None else name
        if not isinstance(selected_name, str) or not selected_name.strip():
            raise ValueError("Project name must be a non-empty string.")
        selected_name = selected_name.strip()
        path_key = os.path.normcase(normalized_path)
        created_at = datetime.now(UTC).isoformat()

        try:
            with self._connection() as connection:
                cursor = connection.execute(
                    """
                    INSERT INTO registered_projects
                        (name, project_path, path_key, created_at)
                    VALUES (?, ?, ?, ?)
                    """,
                    (selected_name, normalized_path, path_key, created_at),
                )
                project_id = cursor.lastrowid
                if project_id is None:
                    raise RuntimeError("SQLite did not return a project identifier.")
                _record_activity(
                    connection,
                    "project.registered",
                    {"project_id": int(project_id)},
                )
        except sqlite3.IntegrityError as exc:
            raise ValueError("Project is already registered.") from exc

        return RegisteredProject(
            project_id=int(project_id),
            name=selected_name,
            project_path=normalized_path,
            created_at=created_at,
        )

    def list_registered_projects(self) -> tuple[RegisteredProject, ...]:
        """Return registered projects in stable, case-insensitive name order."""
        self._require_schema(3, "Project registration")
        with self._connection() as connection:
            rows = connection.execute(
                """
                SELECT id, name, project_path, created_at
                FROM registered_projects
                ORDER BY name COLLATE NOCASE, id
                """
            ).fetchall()
        return tuple(
            RegisteredProject(
                project_id=int(row["id"]),
                name=str(row["name"]),
                project_path=str(row["project_path"]),
                created_at=str(row["created_at"]),
            )
            for row in rows
        )

    def remove_registered_project(self, project_id: int) -> bool:
        """Remove registration metadata only; never delete project files."""
        self._require_schema(3, "Project registration")
        if (
            isinstance(project_id, bool)
            or not isinstance(project_id, int)
            or project_id < 1
        ):
            raise ValueError("Project ID must be a positive integer.")
        with self._connection() as connection:
            cursor = connection.execute(
                "DELETE FROM registered_projects WHERE id = ?",
                (project_id,),
            )
            removed = cursor.rowcount > 0
            if removed:
                _record_activity(
                    connection,
                    "project.unregistered",
                    {"project_id": project_id},
                )
        return removed

    def save_project_snapshot(
        self,
        project_path: Path | str,
        report_json: str,
    ) -> int:
        """Persist one JSON project-health report in the initialized local store."""
        if self.schema_version() < 2:
            raise RuntimeError("Local history is not initialized; run 'omnora init' first.")
        validated_report = _validate_snapshot_report(report_json)
        normalized_path = str(Path(project_path).expanduser().resolve())
        created_at = datetime.now(UTC).isoformat()
        with self._connection() as connection:
            cursor = connection.execute(
                """
                INSERT INTO project_snapshots (project_path, created_at, report_json)
                VALUES (?, ?, ?)
                """,
                (normalized_path, created_at, validated_report),
            )
            snapshot_id = cursor.lastrowid
            if snapshot_id is None:
                raise RuntimeError("SQLite did not return a snapshot identifier.")
            _record_activity(
                connection,
                "snapshot.saved",
                {"snapshot_id": int(snapshot_id)},
            )
        return int(snapshot_id)

    def list_project_snapshots(
        self,
        project_path: Path | str,
        *,
        limit: int = 20,
    ) -> tuple[ProjectSnapshot, ...]:
        """Return the newest snapshots for one normalized project path."""
        if (
            isinstance(limit, bool)
            or not isinstance(limit, int)
            or not 1 <= limit <= 1_000
        ):
            raise ValueError("Snapshot history limit must be between 1 and 1000.")
        if self.schema_version() < 2:
            raise RuntimeError("Local history is not initialized; run 'omnora init' first.")

        normalized_path = str(Path(project_path).expanduser().resolve())
        snapshots: list[ProjectSnapshot] = []
        total_bytes = 0
        with self._connection() as connection:
            cursor = connection.execute(
                """
                SELECT id, project_path, created_at, report_json
                FROM project_snapshots
                WHERE project_path = ?
                ORDER BY id DESC
                LIMIT ?
                """,
                (normalized_path, limit),
            )
            for row in cursor:
                report_json = str(row["report_json"])
                report_bytes = len(report_json.encode("utf-8"))
                if total_bytes + report_bytes > MAX_SNAPSHOT_HISTORY_BYTES:
                    break
                total_bytes += report_bytes
                snapshots.append(
                    ProjectSnapshot(
                        snapshot_id=int(row["id"]),
                        project_path=str(row["project_path"]),
                        created_at=str(row["created_at"]),
                        report_json=report_json,
                    )
                )
        return tuple(snapshots)

    def list_activity_events(
        self,
        *,
        limit: int = 50,
        event_type: str | None = None,
    ) -> tuple[ActivityEvent, ...]:
        """Return recent local activity events, newest first."""
        if (
            isinstance(limit, bool)
            or not isinstance(limit, int)
            or not 1 <= limit <= 1_000
        ):
            raise ValueError("Activity limit must be between 1 and 1000.")
        selected_type: str | None = None
        if event_type is not None:
            if not isinstance(event_type, str) or not event_type.strip():
                raise ValueError("Activity event type must be a non-empty string.")
            selected_type = event_type.strip()
        self._require_schema(1, "Activity history")

        query = (
            "SELECT id, event_type, created_at, payload_json FROM activity_events"
        )
        parameters: tuple[object, ...] = ()
        if selected_type is not None:
            query += " WHERE event_type = ?"
            parameters = (selected_type,)
        query += " ORDER BY id DESC LIMIT ?"
        parameters += (limit,)
        with self._connection() as connection:
            rows = connection.execute(query, parameters).fetchall()
        return tuple(
            ActivityEvent(
                event_id=int(row["id"]),
                event_type=str(row["event_type"]),
                created_at=str(row["created_at"]),
                payload=_decode_activity_payload(row["payload_json"]),
            )
            for row in rows
        )

    def integrity_check(self) -> IntegrityReport:
        """Run SQLite integrity and foreign-key checks on the existing database."""
        if not self.path.exists():
            raise RuntimeError("Local database does not exist; run 'omnora init' first.")
        size_bytes = self.path.stat().st_size
        try:
            with self._connection() as connection:
                raw_messages = [
                    str(row[0])
                    for row in connection.execute(
                        f"PRAGMA integrity_check({MAX_INTEGRITY_MESSAGES})"
                    ).fetchall()
                ]
                foreign_key_rows = connection.execute(
                    "PRAGMA foreign_key_check"
                ).fetchmany(MAX_INTEGRITY_MESSAGES)
                try:
                    schema_version = self._read_schema_version(connection)
                except sqlite3.DatabaseError:
                    schema_version = 0
        except sqlite3.DatabaseError as exc:
            return IntegrityReport(
                ok=False,
                schema_version=0,
                messages=(str(exc),),
                foreign_key_violations=0,
                size_bytes=size_bytes,
            )

        messages = () if raw_messages == ["ok"] else tuple(raw_messages)
        if schema_version < 1:
            messages = messages + (
                "Local database is not initialized; run 'omnora init' first.",
            )
        ok = not messages and not foreign_key_rows
        return IntegrityReport(
            ok=ok,
            schema_version=schema_version,
            messages=messages,
            foreign_key_violations=len(foreign_key_rows),
            size_bytes=size_bytes,
        )

    def backup(
        self,
        destination: Path | str,
        *,
        overwrite: bool = False,
    ) -> BackupReport:
        """Create a verified SQLite backup at an explicit local destination."""
        self._require_schema(1, "Local database backup")
        selected = _prepare_destination(
            self.path,
            destination,
            overwrite=overwrite,
            label="Backup",
        )
        descriptor, temp_name = tempfile.mkstemp(
            prefix=f".{selected.name}.",
            suffix=".tmp",
            dir=selected.parent,
        )
        os.close(descriptor)
        temp_path = Path(temp_name)
        try:
            with self._connection() as source_connection:
                with closing(sqlite3.connect(temp_path)) as target_connection:
                    source_connection.backup(target_connection)
                    target_connection.commit()
            with closing(sqlite3.connect(temp_path)) as check_connection:
                rows = [
                    str(row[0])
                    for row in check_connection.execute(
                        f"PRAGMA integrity_check({MAX_INTEGRITY_MESSAGES})"
                    ).fetchall()
                ]
                foreign_key_rows = check_connection.execute(
                    "PRAGMA foreign_key_check"
                ).fetchmany(MAX_INTEGRITY_MESSAGES)
            if rows != ["ok"] or foreign_key_rows:
                detail = "; ".join(rows)
                if foreign_key_rows:
                    detail = f"{detail}; {len(foreign_key_rows)} foreign key violation(s)"
                raise RuntimeError(f"Backup verification failed: {detail}")
            if selected.exists() and not overwrite:
                raise FileExistsError(
                    "Backup destination already exists; pass overwrite=True to replace it."
                )
            os.replace(temp_path, selected)
        except BaseException:
            temp_path.unlink(missing_ok=True)
            raise

        size_bytes = selected.stat().st_size
        with self._connection() as connection:
            _record_activity(
                connection,
                "store.backed_up",
                {"size_bytes": size_bytes},
            )
        return BackupReport(
            source=self.path.resolve(),
            destination=selected.resolve(),
            size_bytes=size_bytes,
            schema_version=self.schema_version(),
            created_at=datetime.now(UTC).isoformat(),
        )

    def export_data(
        self,
        destination: Path | str,
        *,
        overwrite: bool = False,
    ) -> ExportReport:
        """Export registrations, snapshots, and activity to a bounded JSON bundle."""
        self._require_schema(3, "Local data export")
        stored_schema_version = self.schema_version()
        selected = _prepare_destination(
            self.path,
            destination,
            overwrite=overwrite,
            label="Export",
        )
        exported_at = datetime.now(UTC).isoformat()
        total_content_bytes = 0

        def account(content: str) -> None:
            nonlocal total_content_bytes
            total_content_bytes += len(content.encode("utf-8"))
            if total_content_bytes > MAX_EXPORT_BYTES:
                raise ValueError(
                    f"Local data export exceeds the {MAX_EXPORT_BYTES}-byte size limit."
                )

        projects: list[dict[str, object]] = []
        snapshots: list[dict[str, object]] = []
        events: list[dict[str, object]] = []
        with self._connection() as connection:
            for row in connection.execute(
                """
                SELECT name, project_path, created_at
                FROM registered_projects
                ORDER BY id
                """
            ):
                name = str(row["name"])
                project_path = str(row["project_path"])
                account(name)
                account(project_path)
                projects.append(
                    {
                        "name": name,
                        "project_path": project_path,
                        "created_at": str(row["created_at"]),
                    }
                )
            for row in connection.execute(
                """
                SELECT project_path, created_at, report_json
                FROM project_snapshots
                ORDER BY id
                """
            ):
                report_json = str(row["report_json"])
                account(report_json)
                snapshots.append(
                    {
                        "project_path": str(row["project_path"]),
                        "created_at": str(row["created_at"]),
                        "report_json": report_json,
                    }
                )
            for row in connection.execute(
                """
                SELECT event_type, created_at, payload_json
                FROM activity_events
                ORDER BY id
                """
            ):
                payload_json = str(row["payload_json"])
                account(payload_json)
                events.append(
                    {
                        "event_type": str(row["event_type"]),
                        "created_at": str(row["created_at"]),
                        "payload": _decode_activity_payload(payload_json),
                    }
                )

        bundle = {
            "format": EXPORT_FORMAT,
            "format_version": EXPORT_FORMAT_VERSION,
            "schema_version": stored_schema_version,
            "exported_at": exported_at,
            "registered_projects": projects,
            "project_snapshots": snapshots,
            "activity_events": events,
        }
        try:
            encoded = (
                json.dumps(
                    bundle,
                    ensure_ascii=False,
                    indent=2,
                    sort_keys=True,
                    allow_nan=False,
                )
                + "\n"
            ).encode("utf-8")
        except (TypeError, ValueError, RecursionError) as exc:
            raise ValueError("Local data export could not be serialized.") from exc
        if len(encoded) > MAX_EXPORT_BYTES:
            raise ValueError(
                f"Local data export exceeds the {MAX_EXPORT_BYTES}-byte size limit."
            )
        _write_atomic(selected, encoded, overwrite=overwrite)
        with self._connection() as connection:
            _record_activity(
                connection,
                "store.exported",
                {
                    "registered_projects": len(projects),
                    "project_snapshots": len(snapshots),
                    "activity_events": len(events),
                },
            )
        return ExportReport(
            source=self.path.resolve(),
            destination=selected.resolve(),
            size_bytes=len(encoded),
            schema_version=stored_schema_version,
            registered_projects=len(projects),
            project_snapshots=len(snapshots),
            activity_events=len(events),
            exported_at=exported_at,
        )

    def import_data(self, source: Path | str) -> ImportReport:
        """Merge a bounded JSON export into the initialized local store."""
        self._require_schema(3, "Local data import")
        selected = Path(source).expanduser()
        if not selected.exists():
            raise FileNotFoundError(f"Import source does not exist: {selected}")
        if not selected.is_file():
            raise ValueError("Import source must be a file.")
        try:
            with selected.open("rb") as stream:
                raw = stream.read(MAX_EXPORT_BYTES + 1)
        except OSError as exc:
            raise ValueError(f"Unable to read import source: {exc}") from exc
        if len(raw) > MAX_EXPORT_BYTES:
            raise ValueError(
                f"Import source exceeds the {MAX_EXPORT_BYTES}-byte size limit."
            )

        def reject_non_finite(value: str) -> None:
            raise ValueError(f"Import source contains unsupported JSON value: {value}")

        try:
            bundle = json.loads(
                raw.decode("utf-8"),
                parse_constant=reject_non_finite,
            )
        except (UnicodeError, json.JSONDecodeError, ValueError, RecursionError) as exc:
            raise ValueError("Import source must be valid UTF-8 JSON.") from exc
        if not isinstance(bundle, dict):
            raise ValueError("Import source must contain a JSON object at its root.")
        if (
            bundle.get("format") != EXPORT_FORMAT
            or bundle.get("format_version") != EXPORT_FORMAT_VERSION
        ):
            raise ValueError("Unsupported OMNORA export format.")
        imported_schema = bundle.get("schema_version")
        if (
            isinstance(imported_schema, bool)
            or not isinstance(imported_schema, int)
            or imported_schema < 1
        ):
            raise ValueError("Unsupported export schema version.")
        if imported_schema > SCHEMA_VERSION:
            raise ValueError(
                "Import was created by a newer OMNORA schema; upgrade OMNORA first."
            )

        raw_projects = bundle.get("registered_projects")
        raw_snapshots = bundle.get("project_snapshots")
        raw_events = bundle.get("activity_events")
        if (
            not isinstance(raw_projects, list)
            or not isinstance(raw_snapshots, list)
            or not isinstance(raw_events, list)
        ):
            raise ValueError("Export bundle is missing required record lists.")

        projects: list[tuple[str, str, str]] = []
        for item in raw_projects:
            if not isinstance(item, dict):
                raise ValueError("Invalid exported project record.")
            name = item.get("name")
            project_path = item.get("project_path")
            created_at = item.get("created_at")
            if (
                not isinstance(name, str)
                or not name.strip()
                or len(name) > MAX_IMPORTED_NAME_LENGTH
            ):
                raise ValueError("Invalid exported project name.")
            if (
                not isinstance(project_path, str)
                or not project_path.strip()
                or len(project_path) > MAX_IMPORTED_PATH_LENGTH
            ):
                raise ValueError("Invalid exported project path.")
            if not isinstance(created_at, str) or not created_at.strip():
                raise ValueError("Invalid exported project timestamp.")
            projects.append((name.strip(), project_path.strip(), created_at))

        snapshots: list[tuple[str, str, str]] = []
        for item in raw_snapshots:
            if not isinstance(item, dict):
                raise ValueError("Invalid exported snapshot record.")
            project_path = item.get("project_path")
            created_at = item.get("created_at")
            report_json = item.get("report_json")
            if (
                not isinstance(project_path, str)
                or not project_path.strip()
                or len(project_path) > MAX_IMPORTED_PATH_LENGTH
            ):
                raise ValueError("Invalid exported snapshot path.")
            if not isinstance(created_at, str) or not created_at.strip():
                raise ValueError("Invalid exported snapshot timestamp.")
            try:
                validated_report = _validate_snapshot_report(report_json)
            except ValueError as exc:
                raise ValueError(f"Invalid exported snapshot report: {exc}") from exc
            snapshots.append((project_path.strip(), created_at, validated_report))

        events: list[tuple[str, str, str]] = []
        for item in raw_events:
            if not isinstance(item, dict):
                raise ValueError("Invalid exported activity record.")
            event_type = item.get("event_type")
            created_at = item.get("created_at")
            payload = item.get("payload")
            if not isinstance(event_type, str) or not event_type.strip():
                raise ValueError("Invalid exported activity event type.")
            if not isinstance(created_at, str) or not created_at.strip():
                raise ValueError("Invalid exported activity timestamp.")
            try:
                payload_json = _encode_activity_payload(payload)
            except ValueError as exc:
                raise ValueError(f"Invalid exported activity payload: {exc}") from exc
            events.append((event_type.strip(), created_at, payload_json))

        projects_added = 0
        projects_skipped = 0
        snapshots_added = 0
        snapshots_skipped = 0
        events_added = 0
        events_skipped = 0
        with self._connection() as connection:
            for name, project_path, created_at in projects:
                cursor = connection.execute(
                    """
                    INSERT OR IGNORE INTO registered_projects
                        (name, project_path, path_key, created_at)
                    VALUES (?, ?, ?, ?)
                    """,
                    (name, project_path, os.path.normcase(project_path), created_at),
                )
                if cursor.rowcount > 0:
                    projects_added += 1
                else:
                    projects_skipped += 1

            for project_path, created_at, report_json in snapshots:
                existing = connection.execute(
                    """
                    SELECT 1 FROM project_snapshots
                    WHERE project_path = ? AND created_at = ? AND report_json = ?
                    LIMIT 1
                    """,
                    (project_path, created_at, report_json),
                ).fetchone()
                if existing is not None:
                    snapshots_skipped += 1
                    continue
                connection.execute(
                    """
                    INSERT INTO project_snapshots
                        (project_path, created_at, report_json)
                    VALUES (?, ?, ?)
                    """,
                    (project_path, created_at, report_json),
                )
                snapshots_added += 1

            for event_type, created_at, payload_json in events:
                existing = connection.execute(
                    """
                    SELECT 1 FROM activity_events
                    WHERE event_type = ? AND created_at = ? AND payload_json = ?
                    LIMIT 1
                    """,
                    (event_type, created_at, payload_json),
                ).fetchone()
                if existing is not None:
                    events_skipped += 1
                    continue
                connection.execute(
                    """
                    INSERT INTO activity_events
                        (event_type, created_at, payload_json)
                    VALUES (?, ?, ?)
                    """,
                    (event_type, created_at, payload_json),
                )
                events_added += 1
            _record_activity(
                connection,
                "store.imported",
                {
                    "registered_projects_added": projects_added,
                    "project_snapshots_added": snapshots_added,
                    "activity_events_added": events_added,
                },
            )

        return ImportReport(
            source=selected.resolve(),
            registered_projects_added=projects_added,
            registered_projects_skipped=projects_skipped,
            project_snapshots_added=snapshots_added,
            project_snapshots_skipped=snapshots_skipped,
            activity_events_added=events_added,
            activity_events_skipped=events_skipped,
        )

    def prune_history(
        self,
        *,
        keep_snapshots: int | None = None,
        keep_activity: int | None = None,
        older_than_days: int | None = None,
        dry_run: bool = True,
    ) -> PruneReport:
        """Preview or trim snapshots and activity using explicit retention rules.

        Each supplied rule marks matching records for removal:
        ``older_than_days`` matches snapshots and activity events older than
        the cutoff, ``keep_snapshots`` matches snapshots beyond the newest N
        per project path, and ``keep_activity`` matches activity events beyond
        the newest N overall.
        """
        if not isinstance(dry_run, bool):
            raise ValueError("dry_run must be a boolean.")
        if keep_snapshots is not None and (
            isinstance(keep_snapshots, bool)
            or not 1 <= keep_snapshots <= MAX_RETENTION_RECORDS
        ):
            raise ValueError(
                f"keep_snapshots must be between 1 and {MAX_RETENTION_RECORDS}."
            )
        if keep_activity is not None and (
            isinstance(keep_activity, bool)
            or not 0 <= keep_activity <= MAX_RETENTION_RECORDS
        ):
            raise ValueError(
                f"keep_activity must be between 0 and {MAX_RETENTION_RECORDS}."
            )
        if older_than_days is not None and (
            isinstance(older_than_days, bool)
            or not 1 <= older_than_days <= MAX_RETENTION_DAYS
        ):
            raise ValueError(
                f"older_than_days must be between 1 and {MAX_RETENTION_DAYS}."
            )
        if (
            keep_snapshots is None
            and keep_activity is None
            and older_than_days is None
        ):
            raise ValueError("At least one retention rule is required.")
        self._require_schema(2, "Local store retention")

        cutoff = (
            (datetime.now(UTC) - timedelta(days=older_than_days)).isoformat()
            if older_than_days is not None
            else None
        )
        with self._connection() as connection:
            total_snapshots = int(
                connection.execute(
                    "SELECT COUNT(*) FROM project_snapshots"
                ).fetchone()[0]
            )
            total_activity = int(
                connection.execute(
                    "SELECT COUNT(*) FROM activity_events"
                ).fetchone()[0]
            )

            def apply_rule(
                table: str,
                conditions: list[str],
                parameters: list[object],
            ) -> int:
                if not conditions:
                    return 0
                where = " AND ".join(conditions)
                if dry_run:
                    row = connection.execute(
                        f"SELECT COUNT(*) FROM {table} WHERE {where}",
                        parameters,
                    ).fetchone()
                    return int(row[0]) if row is not None else 0
                cursor = connection.execute(
                    f"DELETE FROM {table} WHERE {where}",
                    parameters,
                )
                return max(int(cursor.rowcount), 0)

            snapshot_conditions: list[str] = []
            snapshot_parameters: list[object] = []
            if cutoff is not None:
                snapshot_conditions.append("created_at < ?")
                snapshot_parameters.append(cutoff)
            if keep_snapshots is not None:
                snapshot_conditions.append(
                    """
                    id NOT IN (
                        SELECT id FROM (
                            SELECT id, ROW_NUMBER() OVER (
                                PARTITION BY project_path ORDER BY id DESC
                            ) AS snapshot_rank
                            FROM project_snapshots
                        ) WHERE snapshot_rank <= ?
                    )
                    """
                )
                snapshot_parameters.append(keep_snapshots)
            snapshots_removed = apply_rule(
                "project_snapshots",
                snapshot_conditions,
                snapshot_parameters,
            )

            activity_conditions: list[str] = []
            activity_parameters: list[object] = []
            if cutoff is not None:
                activity_conditions.append("created_at < ?")
                activity_parameters.append(cutoff)
            if keep_activity is not None:
                activity_conditions.append(
                    """
                    id NOT IN (
                        SELECT id FROM activity_events
                        ORDER BY id DESC LIMIT ?
                    )
                    """
                )
                activity_parameters.append(keep_activity)
            activity_removed = apply_rule(
                "activity_events",
                activity_conditions,
                activity_parameters,
            )

            if not dry_run and (snapshots_removed or activity_removed):
                _record_activity(
                    connection,
                    "store.pruned",
                    {
                        "snapshots_removed": snapshots_removed,
                        "activity_events_removed": activity_removed,
                        "older_than_days": older_than_days,
                    },
                )

            if dry_run:
                snapshots_remaining = total_snapshots - snapshots_removed
                activity_remaining = total_activity - activity_removed
            else:
                snapshots_remaining = int(
                    connection.execute(
                        "SELECT COUNT(*) FROM project_snapshots"
                    ).fetchone()[0]
                )
                activity_remaining = int(
                    connection.execute(
                        "SELECT COUNT(*) FROM activity_events"
                    ).fetchone()[0]
                )

        return PruneReport(
            dry_run=dry_run,
            cutoff=cutoff,
            snapshots_removed=snapshots_removed,
            snapshots_remaining=snapshots_remaining,
            activity_events_removed=activity_removed,
            activity_events_remaining=activity_remaining,
        )

    def restore_backup(
        self,
        source: Path | str,
        *,
        pre_restore_backup: bool = True,
    ) -> RestoreReport:
        """Replace the local store with a verified backup, migrating it if needed."""
        if not isinstance(pre_restore_backup, bool):
            raise ValueError("pre_restore_backup must be a boolean.")
        selected = Path(source).expanduser()
        if not selected.exists():
            raise FileNotFoundError(f"Restore source does not exist: {selected}")
        if not selected.is_file():
            raise ValueError("Restore source must be a file.")
        if self.path.exists() and _paths_identical(self.path, selected):
            raise ValueError("Restore source must differ from the local database.")
        source_size = selected.stat().st_size
        if source_size > MAX_RESTORE_BYTES:
            raise ValueError(
                f"Restore source exceeds the {MAX_RESTORE_BYTES}-byte size limit."
            )

        self.path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        temp_path = _copy_restore_source(selected, self.path.parent)
        try:
            restored_schema = _validate_sqlite_store(
                temp_path,
                description="Restore source",
            )
            Database(temp_path).initialize()
            restored_schema = _validate_sqlite_store(
                temp_path,
                description="Restore source",
            )
            pre_restore_path: Path | None = None
            if pre_restore_backup and self.path.exists():
                pre_restore_path = _create_pre_restore_copy(self.path)
            os.replace(temp_path, self.path)
            for suffix in ("-wal", "-shm", "-journal"):
                Path(f"{self.path}{suffix}").unlink(missing_ok=True)
            if os.name != "nt":
                os.chmod(self.path, 0o600)
            with self._connection() as connection:
                _record_activity(
                    connection,
                    "store.restored",
                    {
                        "schema_version": restored_schema,
                        "pre_restore_backup": pre_restore_path is not None,
                    },
                )
            restored_at = datetime.now(UTC).isoformat()
            size_bytes = self.path.stat().st_size
            return RestoreReport(
                source=selected.resolve(),
                destination=self.path.resolve(),
                pre_restore_backup=(
                    pre_restore_path.resolve() if pre_restore_path is not None else None
                ),
                schema_version=restored_schema,
                size_bytes=size_bytes,
                restored_at=restored_at,
            )
        except BaseException:
            temp_path.unlink(missing_ok=True)
            raise
