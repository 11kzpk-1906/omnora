"""Local SQLite storage with explicit, version-aware initialization."""

from __future__ import annotations

import sqlite3
from pathlib import Path

SCHEMA_VERSION = 1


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

    def initialize(self) -> None:
        """Create or upgrade the local schema without downgrading newer data."""
        with self.connect() as connection:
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
            connection.execute(
                """
                INSERT INTO omnora_metadata (key, value)
                VALUES ('schema_version', ?)
                ON CONFLICT(key) DO UPDATE SET value = excluded.value
                """,
                (str(SCHEMA_VERSION),),
            )

    def schema_version(self) -> int:
        """Return the stored schema version, or zero before initialization."""
        if not self.path.exists():
            return 0
        with self.connect() as connection:
            row = connection.execute(
                "SELECT value FROM omnora_metadata WHERE key = 'schema_version'"
            ).fetchone()
        return int(row["value"]) if row else 0
