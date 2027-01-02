"""Local FastAPI application exposing read-only OMNORA status."""

import sqlite3
from pathlib import Path
from typing import Any

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

from omnora import __version__
from omnora.core.config import load_config
from omnora.core.database import Database
from omnora.core.diagnostics import run_diagnostics
from omnora.intelligence.inspector import inspect_project

MAX_INSPECT_PATH_CHARS = 4_096

app = FastAPI(
    title="OMNORA API",
    description="Local-first project intelligence platform",
    version=__version__,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173"],
    allow_methods=["GET", "POST"],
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


class RegisterProjectRequest(BaseModel):
    """Payload for registering an existing local project directory."""

    path: str
    name: str | None = None


class InspectProjectRequest(BaseModel):
    """Payload for read-only source inspection of an explicit local directory."""

    path: str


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


@app.post("/api/initialize")
def initialize_storage() -> dict[str, Any]:
    """Explicitly create or upgrade the local OMNORA database."""
    try:
        database = Database(load_config().database_path)
        database.initialize()
        schema_version = database.schema_version()
    except (OSError, RuntimeError, ValueError, sqlite3.Error) as exc:
        raise HTTPException(
            status_code=409,
            detail="The local OMNORA database could not be initialized.",
        ) from exc
    return {"database_initialized": True, "schema_version": schema_version}


@app.post("/api/inspect")
def inspect_project_endpoint(request: InspectProjectRequest) -> dict[str, Any]:
    """Summarize supported source files in an explicit local directory."""
    if not request.path.strip():
        raise HTTPException(status_code=400, detail="A project path is required.")
    if len(request.path) > MAX_INSPECT_PATH_CHARS:
        raise HTTPException(
            status_code=400,
            detail="The project path exceeds the supported length.",
        )
    try:
        report = inspect_project(Path(request.path))
    except (OSError, ValueError) as exc:
        raise HTTPException(
            status_code=400,
            detail="Project path must be an existing directory.",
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


@app.post("/api/projects", status_code=201)
def register_project(request: RegisterProjectRequest) -> dict[str, Any]:
    """Register an existing directory without scanning or modifying it."""
    try:
        database = Database(load_config().database_path)
    except (OSError, RuntimeError, ValueError, sqlite3.Error) as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    if database.schema_version() < 3:
        raise HTTPException(
            status_code=409,
            detail="Local database is not initialized; run 'omnora init' first.",
        )
    try:
        project = database.register_project(request.path, name=request.name)
    except ValueError as exc:
        status_code = 409 if "already registered" in str(exc) else 400
        raise HTTPException(status_code=status_code, detail=str(exc)) from exc
    except (OSError, RuntimeError, sqlite3.Error) as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    return {
        "id": project.project_id,
        "name": project.name,
        "path": project.project_path,
        "created_at": project.created_at,
    }
