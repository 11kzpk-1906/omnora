"""Local FastAPI application exposing read-only OMNORA status."""

import sqlite3
from typing import Any

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from omnora import __version__
from omnora.core.config import load_config
from omnora.core.database import Database
from omnora.core.diagnostics import run_diagnostics

app = FastAPI(
    title="OMNORA API",
    description="Local-first project intelligence platform",
    version=__version__,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173"],
    allow_methods=["GET"],
    allow_headers=["Content-Type"],
)


def _registered_projects() -> tuple[bool, list[dict[str, Any]]]:
    """Return (initialized, projects) without ever creating a database."""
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


@app.get("/api/health")
def health() -> dict[str, Any]:
    initialized, _projects = _registered_projects()
    return {
        "status": "healthy",
        "application": "OMNORA",
        "mode": "local",
        "version": __version__,
        "database_initialized": initialized,
    }


@app.get("/api/dashboard")
def dashboard() -> dict[str, Any]:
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
