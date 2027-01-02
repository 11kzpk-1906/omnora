"""Tests for the local FastAPI application (requires the ``api`` extra)."""

import pytest

pytest.importorskip("fastapi")

from fastapi.testclient import TestClient  # noqa: E402

from omnora.api.app import app  # noqa: E402
from omnora.core.database import Database  # noqa: E402


@pytest.fixture
def client(tmp_path, monkeypatch):
    from omnora.core import config

    monkeypatch.setattr(config, "get_config_dir", lambda: tmp_path / "config")
    monkeypatch.setattr(config, "get_data_dir", lambda: tmp_path / "data")
    return TestClient(app), tmp_path


def test_health_reports_local_mode_and_uninitialized_database(client) -> None:
    test_client, tmp_path = client
    response = test_client.get("/api/health")
    assert response.status_code == 200
    payload = response.json()
    assert payload["status"] == "healthy"
    assert payload["mode"] == "local"
    assert payload["database_initialized"] is False
    assert not (tmp_path / "data" / "omnora.sqlite3").exists()


def test_dashboard_without_initialization_creates_no_database(client) -> None:
    test_client, tmp_path = client
    response = test_client.get("/api/dashboard")
    assert response.status_code == 200
    payload = response.json()
    assert payload["projects"] == 0
    assert payload["registered_projects"] == []
    assert payload["database_initialized"] is False
    assert payload["diagnostics"]
    assert payload["issues"] == sum(
        1 for item in payload["diagnostics"] if item["status"] != "ok"
    )
    assert payload["system_status"] in {"ready", "warning"}
    assert not (tmp_path / "data" / "omnora.sqlite3").exists()


def test_dashboard_lists_registered_projects(client) -> None:
    test_client, tmp_path = client
    project = tmp_path / "sample"
    project.mkdir()
    database = Database(tmp_path / "data" / "omnora.sqlite3")
    database.initialize()
    database.register_project(project, name="Sample")

    response = test_client.get("/api/dashboard")
    assert response.status_code == 200
    payload = response.json()
    assert payload["database_initialized"] is True
    assert payload["projects"] == 1
    assert payload["registered_projects"][0]["name"] == "Sample"
    assert payload["registered_projects"][0]["path"] == str(project.resolve())

    health = test_client.get("/api/health").json()
    assert health["database_initialized"] is True


def test_register_project_endpoint(client) -> None:
    test_client, tmp_path = client
    uninitialized = test_client.post(
        "/api/projects", json={"path": str(tmp_path)}
    )
    assert uninitialized.status_code == 409

    database = Database(tmp_path / "data" / "omnora.sqlite3")
    database.initialize()
    project = tmp_path / "sample"
    project.mkdir()

    created = test_client.post(
        "/api/projects", json={"path": str(project), "name": "Sample"}
    )
    assert created.status_code == 201
    payload = created.json()
    assert payload["id"] == 1
    assert payload["name"] == "Sample"
    assert payload["path"] == str(project.resolve())

    duplicate = test_client.post("/api/projects", json={"path": str(project)})
    assert duplicate.status_code == 409

    missing = test_client.post(
        "/api/projects", json={"path": str(tmp_path / "missing")}
    )
    assert missing.status_code == 400

    listed = test_client.get("/api/dashboard").json()
    assert listed["projects"] == 1


def test_dashboard_degrades_when_config_is_broken(client, monkeypatch) -> None:
    import omnora.api.app as api_app

    test_client, _tmp_path = client

    def broken_config():
        raise ValueError("bad config")

    monkeypatch.setattr(api_app, "load_config", broken_config)
    payload = test_client.get("/api/dashboard").json()
    assert payload["database_initialized"] is False
    assert payload["projects"] == 0
    assert payload["registered_projects"] == []
def test_dashboard_degrades_when_database_file_is_corrupt(client) -> None:
    test_client, tmp_path = client
    database_path = tmp_path / "data" / "omnora.sqlite3"
    database_path.parent.mkdir(parents=True)
    database_path.write_bytes(b"not a SQLite database")

    response = test_client.get("/api/dashboard")

    assert response.status_code == 200
    payload = response.json()
    assert payload["database_initialized"] is False
    assert payload["projects"] == 0
    assert payload["registered_projects"] == []


def test_initialize_endpoint_creates_local_database(client) -> None:
    test_client, _tmp_path = client

    response = test_client.post("/api/initialize")

    assert response.status_code == 200
    payload = response.json()
    assert payload == {"database_initialized": True, "schema_version": 4}
    health = test_client.get("/api/health").json()
    assert health["database_initialized"] is True


def test_initialize_endpoint_hides_storage_errors(client, monkeypatch) -> None:
    import omnora.api.app as api_module

    test_client, _tmp_path = client

    class BrokenDatabase:
        def __init__(self, _path) -> None:
            raise OSError("private database detail")

    monkeypatch.setattr(api_module, "Database", BrokenDatabase)
    response = test_client.post("/api/initialize")

    assert response.status_code == 409
    assert response.json()["detail"] == "The local OMNORA database could not be initialized."


def test_inspect_endpoint_returns_bounded_summary(client, tmp_path) -> None:
    test_client, _tmp_path = client
    project = tmp_path / "sample"
    project.mkdir()
    (project / "main.py").write_text("print('hello')  # TODO: review\n", encoding="utf-8")

    response = test_client.post("/api/inspect", json={"path": str(project)})

    assert response.status_code == 200
    payload = response.json()
    assert payload["root"] == str(project.resolve())
    assert payload["files_analyzed"] == 1
    assert payload["todo_markers"] == 1
    assert payload["extension_counts"] == {".py": 1}

    for invalid in ("", "   ", "x" * 4_097, str(tmp_path / "missing")):
        failed = test_client.post("/api/inspect", json={"path": invalid})
        assert failed.status_code == 400

