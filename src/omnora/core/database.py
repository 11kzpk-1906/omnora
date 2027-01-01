"""Local SQLite storage with explicit, version-aware initialization."""

from __future__ import annotations

import json
import os
import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

SCHEMA_VERSION = 3
MAX_SNAPSHOT_JSON_BYTES = 10_000_000
MAX_SNAPSHOT_HISTORY_BYTES = 50_000_000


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
            row = connection.execute(
                "SELECT value FROM omnora_metadata WHERE key = 'schema_version'"
            ).fetchone()
            current_version = int(row["value"]) if row else 0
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
            row = connection.execute(
                "SELECT value FROM omnora_metadata WHERE key = 'schema_version'"
            ).fetchone()
        return int(row["value"]) if row else 0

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
        except sqlite3.IntegrityError as exc:
            raise ValueError("Project is already registered.") from exc

        if project_id is None:
            raise RuntimeError("SQLite did not return a project identifier.")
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
        return cursor.rowcount > 0

    def save_project_snapshot(
        self,
        project_path: Path | str,
        report_json: str,
    ) -> int:
        """Persist one JSON project-health report in the initialized local store."""
        if self.schema_version() < 2:
            raise RuntimeError("Local history is not initialized; run 'omnora init' first.")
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

        normalized_path = str(Path(project_path).expanduser().resolve())
        created_at = datetime.now(UTC).isoformat()
        with self._connection() as connection:
            cursor = connection.execute(
                """
                INSERT INTO project_snapshots (project_path, created_at, report_json)
                VALUES (?, ?, ?)
                """,
                (normalized_path, created_at, report_json),
            )
            snapshot_id = cursor.lastrowid
        if snapshot_id is None:
            raise RuntimeError("SQLite did not return a snapshot identifier.")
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
