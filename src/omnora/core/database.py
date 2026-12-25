"""Local SQLite storage with explicit, version-aware initialization."""

from __future__ import annotations

import json
import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

SCHEMA_VERSION = 2


@dataclass(frozen=True, slots=True)
class ProjectSnapshot:
    """A saved local project-health report."""

    snapshot_id: int
    project_path: str
    created_at: str
    report_json: str


class Database:
    """A lightweight SQLite database owned by one OMNORA installation."""

    def __init__(self, path: Path | str) -> None:
        self.path = Path(path).expanduser()

    def connect(self) -> sqlite3.Connection:
        """Open a connection with safe, predictable SQLite settings."""
        self.path.parent.mkdir(parents=True, exist_ok=True)
        connection = sqlite3.connect(self.path, timeout=10.0)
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

    def save_project_snapshot(
        self,
        project_path: Path | str,
        report_json: str,
    ) -> int:
        """Persist one JSON project-health report in the initialized local store."""
        if self.schema_version() < 2:
            raise RuntimeError("Local history is not initialized; run 'omnora init' first.")
        try:
            json.loads(report_json)
        except json.JSONDecodeError as exc:
            raise ValueError("Snapshot report must be valid JSON.") from exc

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
        if isinstance(limit, bool) or not 1 <= limit <= 1_000:
            raise ValueError("Snapshot history limit must be between 1 and 1000.")
        if self.schema_version() < 2:
            raise RuntimeError("Local history is not initialized; run 'omnora init' first.")

        normalized_path = str(Path(project_path).expanduser().resolve())
        with self._connection() as connection:
            rows = connection.execute(
                """
                SELECT id, project_path, created_at, report_json
                FROM project_snapshots
                WHERE project_path = ?
                ORDER BY id DESC
                LIMIT ?
                """,
                (normalized_path, limit),
            ).fetchall()
        return tuple(
            ProjectSnapshot(
                snapshot_id=int(row["id"]),
                project_path=str(row["project_path"]),
                created_at=str(row["created_at"]),
                report_json=str(row["report_json"]),
            )
            for row in rows
        )
