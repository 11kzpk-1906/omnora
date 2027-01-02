"""Bounded JSON-lines bridge for the native OMNORA desktop host.

The bridge is intentionally narrow: it exposes status, analysis, explicit
local-database initialization, and project registration operations. It never
executes project code, and project registration only updates the local OMNORA
registry without scanning or modifying project files.
"""

from __future__ import annotations

import json
import sqlite3
import sys
from pathlib import Path
from typing import Any

from omnora import __version__
from omnora.core.config import load_config
from omnora.core.database import Database
from omnora.core.diagnostics import run_diagnostics
from omnora.intelligence.inspector import inspect_project

MAX_REQUEST_BYTES = 64 * 1024
MAX_RESPONSE_BYTES = 1024 * 1024
MAX_PATH_CHARS = 4_096
MAX_NAME_CHARS = 256


class BridgeRequestError(ValueError):
    """A malformed or unsupported desktop bridge request."""

    def __init__(self, message: str, *, code: str = "invalid_request") -> None:
        super().__init__(message)
        self.code = code


def _required_path(params: dict[str, Any]) -> str:
    root = params.get("path")
    if not isinstance(root, str) or not root.strip():
        raise BridgeRequestError("A project path is required.")
    if len(root) > MAX_PATH_CHARS:
        raise BridgeRequestError("The project path exceeds the supported length.")
    return root


def _initialize_storage(params: dict[str, Any]) -> dict[str, Any]:
    if params:
        raise BridgeRequestError("Request contains unsupported parameters.")
    try:
        database = Database(load_config().database_path)
        database.initialize()
        schema_version = database.schema_version()
    except (OSError, RuntimeError, ValueError, sqlite3.Error):
        print(
            "OMNORA desktop bridge could not initialize the local database.",
            file=sys.stderr,
            flush=True,
        )
        raise BridgeRequestError(
            "The local OMNORA database could not be initialized.",
            code="operation_failed",
        ) from None
    return {"database_initialized": True, "schema_version": schema_version}


def _register_project(params: dict[str, Any]) -> dict[str, Any]:
    if set(params) - {"path", "name"}:
        raise BridgeRequestError("Request contains unsupported parameters.")
    root = _required_path(params)
    name = params.get("name")
    if name is not None:
        if not isinstance(name, str):
            raise BridgeRequestError("Project name must be a string.")
        if len(name) > MAX_NAME_CHARS:
            raise BridgeRequestError("The project name exceeds the supported length.")

    try:
        database = Database(load_config().database_path)
        schema_version = database.schema_version()
    except (OSError, RuntimeError, ValueError, sqlite3.Error):
        print(
            "OMNORA desktop bridge could not open the local database.",
            file=sys.stderr,
            flush=True,
        )
        raise BridgeRequestError(
            "The local OMNORA database could not be opened.",
            code="operation_failed",
        ) from None
    if schema_version < 3:
        raise BridgeRequestError(
            "Local database is not initialized; run 'omnora init' first.",
            code="not_initialized",
        )
    try:
        project = database.register_project(Path(root), name=name)
    except ValueError as exc:
        code = "conflict" if "already registered" in str(exc) else "invalid_request"
        raise BridgeRequestError(str(exc), code=code) from exc
    except (OSError, RuntimeError, sqlite3.Error):
        print(
            "OMNORA desktop bridge could not update the project registry.",
            file=sys.stderr,
            flush=True,
        )
        raise BridgeRequestError(
            "The local project registry could not be updated.",
            code="operation_failed",
        ) from None
    return {
        "id": project.project_id,
        "name": project.name,
        "path": project.project_path,
        "created_at": project.created_at,
    }


def _registered_projects() -> tuple[bool, list[dict[str, Any]]]:
    """Read project registry metadata without initializing or changing storage."""
    try:
        database = Database(load_config().database_path)
        if database.schema_version() < 3:
            return False, []
        projects = [
            {
                "id": project.project_id,
                "name": project.name,
                "path": project.project_path,
                "created_at": project.created_at,
            }
            for project in database.list_registered_projects()
        ]
        return True, projects
    except (OSError, RuntimeError, ValueError, sqlite3.Error):
        return False, []


def _dispatch(method: str, params: dict[str, Any]) -> dict[str, Any]:
    """Dispatch one explicitly allowed operation."""
    if method == "health":
        initialized, _projects = _registered_projects()
        return {
            "status": "healthy",
            "application": "OMNORA",
            "mode": "local",
            "version": __version__,
            "database_initialized": initialized,
        }

    if method == "dashboard":
        initialized, projects = _registered_projects()
        diagnostics = [
            {"name": item.name, "status": item.status, "details": item.details}
            for item in run_diagnostics()
        ]
        issues = sum(1 for item in diagnostics if item["status"] != "ok")
        return {
            "version": __version__,
            "projects": len(projects),
            "registered_projects": projects,
            "database_initialized": initialized,
            "diagnostics": diagnostics,
            "issues": issues,
            "system_status": "ready" if issues == 0 else "warning",
        }

    if method == "list_projects":
        _initialized, projects = _registered_projects()
        return {"registered_projects": projects}

    if method == "inspect_project":
        if set(params) - {"path"}:
            raise BridgeRequestError("Request contains unsupported parameters.")
        root = _required_path(params)
        try:
            report = inspect_project(Path(root))
        except (OSError, ValueError) as exc:
            raise BridgeRequestError(
                "Project path must be an existing directory."
            ) from exc
        return {
            "root": str(report.root),
            "files_analyzed": report.files_analyzed,
            "lines_total": report.lines_total,
            "blank_lines": report.blank_lines,
            "todo_markers": report.todo_markers,
            "files_skipped": report.files_skipped,
            "extension_counts": dict(report.extension_counts),
        }

    if method == "register_project":
        return _register_project(params)

    if method == "initialize_storage":
        return _initialize_storage(params)

    raise BridgeRequestError("Unsupported bridge method.")


def process_request(raw_line: bytes) -> bytes:
    """Validate and process one bounded JSON-lines request."""
    request_id: str | int = "unknown"
    try:
        if len(raw_line) > MAX_REQUEST_BYTES:
            raise BridgeRequestError("Request exceeds the maximum allowed size.")
        decoded = json.loads(raw_line)
        if not isinstance(decoded, dict):
            raise BridgeRequestError("Request must be a JSON object.")
        candidate_id = decoded.get("id")
        if isinstance(candidate_id, bool) or not isinstance(candidate_id, (str, int)):
            raise BridgeRequestError("Request ID must be a string or integer.")
        request_id = candidate_id
        method = decoded.get("method")
        params = decoded.get("params", {})
        if not isinstance(method, str) or not isinstance(params, dict):
            raise BridgeRequestError("Request method and params are invalid.")
        if set(decoded) - {"id", "method", "params"}:
            raise BridgeRequestError("Request contains unsupported fields.")
        result = _dispatch(method, params)
        response = {"id": request_id, "ok": True, "result": result}
    except (json.JSONDecodeError, UnicodeDecodeError, BridgeRequestError) as exc:
        response = {
            "id": request_id,
            "ok": False,
            "error": {
                "code": exc.code if isinstance(exc, BridgeRequestError) else "invalid_request",
                "message": str(exc),
            },
        }
    except Exception:
        # Keep exception details out of the protocol; diagnostics belong on stderr.
        print("OMNORA desktop bridge operation failed.", file=sys.stderr, flush=True)
        response = {
            "id": request_id,
            "ok": False,
            "error": {"code": "operation_failed", "message": "The local operation failed."},
        }

    encoded = json.dumps(response, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    if len(encoded) > MAX_RESPONSE_BYTES:
        encoded = json.dumps(
            {
                "id": request_id,
                "ok": False,
                "error": {
                    "code": "response_too_large",
                    "message": "Response exceeded the size limit.",
                },
            },
            separators=(",", ":"),
        ).encode("utf-8")
    return encoded + b"\n"


def main() -> int:
    """Serve one JSON-lines request per stdin line; stdout is protocol-only."""
    while True:
        raw_line = sys.stdin.buffer.readline(MAX_REQUEST_BYTES + 1)
        if not raw_line:
            break
        if len(raw_line) > MAX_REQUEST_BYTES:
            sys.stdout.buffer.write(process_request(raw_line))
            sys.stdout.buffer.flush()
            break
        if not raw_line.strip():
            continue
        sys.stdout.buffer.write(process_request(raw_line))
        sys.stdout.buffer.flush()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
