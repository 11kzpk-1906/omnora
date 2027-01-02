from __future__ import annotations

import io
import json
import sqlite3
import subprocess
import sys
from pathlib import Path

from omnora.core.database import Database
from omnora.desktop_bridge import MAX_REQUEST_BYTES, MAX_RESPONSE_BYTES, process_request


def _config_at(path: Path):
    return type("Config", (), {"database_path": path})()


def test_bridge_health_returns_local_status_without_initializing_database(
    monkeypatch, tmp_path: Path
) -> None:
    from omnora import desktop_bridge

    database_path = tmp_path / "missing.sqlite3"
    monkeypatch.setattr(desktop_bridge, "load_config", lambda: _config_at(database_path))

    response = json.loads(process_request(b'{"id":"health-1","method":"health"}'))

    assert response["id"] == "health-1"
    assert response["ok"] is True
    assert response["result"]["status"] == "healthy"
    assert response["result"]["database_initialized"] is False
    assert not database_path.exists()


def test_bridge_dashboard_and_project_listing_use_existing_registry(
    monkeypatch, tmp_path: Path
) -> None:
    from omnora import desktop_bridge

    database_path = tmp_path / "omnora.sqlite3"
    database = Database(database_path)
    database.initialize()
    project_path = tmp_path / "sample-project"
    project_path.mkdir()
    database.register_project(project_path, name="Sample Project")
    monkeypatch.setattr(desktop_bridge, "load_config", lambda: _config_at(database_path))

    dashboard = json.loads(process_request(b'{"id":1,"method":"dashboard"}'))
    projects = json.loads(process_request(b'{"id":2,"method":"list_projects"}'))

    assert dashboard["ok"] is True
    assert dashboard["result"]["projects"] == 1
    assert dashboard["result"]["registered_projects"][0]["name"] == "Sample Project"
    assert projects["result"]["registered_projects"][0]["path"] == str(project_path.resolve())


def test_bridge_inspects_only_an_explicit_project_path(tmp_path: Path) -> None:
    project_path = tmp_path / "project"
    project_path.mkdir()
    (project_path / "main.py").write_text("print('hello')  # TODO: review\n", encoding="utf-8")
    request = json.dumps(
        {"id": "inspect", "method": "inspect_project", "params": {"path": str(project_path)}}
    ).encode()

    response = json.loads(process_request(request))

    assert response["ok"] is True
    assert response["result"]["files_analyzed"] == 1
    assert response["result"]["todo_markers"] == 1


def test_bridge_requires_an_explicit_inspection_path() -> None:
    response = json.loads(
        process_request(b'{"id":11,"method":"inspect_project","params":{}}')
    )

    assert response["ok"] is False
    assert response["error"]["code"] == "invalid_request"


def test_bridge_rejects_unknown_methods() -> None:
    response = json.loads(process_request(b'{"id":2,"method":"run_shell"}'))

    assert response["ok"] is False
    assert response["error"]["code"] == "invalid_request"


def test_bridge_rejects_extra_request_fields() -> None:
    response = json.loads(
        process_request(b'{"id":3,"method":"health","shell":"not-allowed"}')
    )

    assert response["ok"] is False
    assert response["error"]["code"] == "invalid_request"


def test_bridge_rejects_oversized_request() -> None:
    response = json.loads(process_request(b"x" * (MAX_REQUEST_BYTES + 1)))

    assert response["ok"] is False
    assert response["error"]["code"] == "invalid_request"


def test_bridge_rejects_invalid_request_shape() -> None:
    response = json.loads(process_request(b'{"id":true,"method":"health"}'))

    assert response["ok"] is False
    assert response["error"]["code"] == "invalid_request"


def test_bridge_rejects_invalid_json() -> None:
    response = json.loads(process_request(b"{not-json"))

    assert response["ok"] is False
    assert response["error"]["code"] == "invalid_request"


def test_bridge_contains_operation_exceptions(monkeypatch) -> None:
    from omnora import desktop_bridge

    def fail(_method: str, _params: dict[str, object]) -> dict[str, object]:
        raise sqlite3.OperationalError("private database detail")

    monkeypatch.setattr(desktop_bridge, "_dispatch", fail)
    response = json.loads(process_request(b'{"id":4,"method":"health"}'))

    assert response["ok"] is False
    assert response["error"]["code"] == "operation_failed"
    assert "private database detail" not in json.dumps(response)


def test_bridge_caps_oversized_responses(monkeypatch) -> None:
    from omnora import desktop_bridge

    def oversized(_method: str, _params: dict[str, object]) -> dict[str, object]:
        return {"payload": "x" * MAX_RESPONSE_BYTES}

    monkeypatch.setattr(desktop_bridge, "_dispatch", oversized)
    response = json.loads(process_request(b'{"id":5,"method":"health"}'))

    assert response["ok"] is False
    assert response["error"]["code"] == "response_too_large"


def test_bridge_main_uses_one_json_response_per_request(monkeypatch) -> None:
    from omnora import desktop_bridge

    source = io.TextIOWrapper(io.BytesIO(b'{"id":9,"method":"health"}\n'))
    destination_buffer = io.BytesIO()
    destination = io.TextIOWrapper(destination_buffer)
    monkeypatch.setattr(sys, "stdin", source)
    monkeypatch.setattr(sys, "stdout", destination)

    assert desktop_bridge.main() == 0
    destination.flush()
    result = json.loads(destination_buffer.getvalue())

    assert result["id"] == 9
    assert result["ok"] is True


def test_bridge_stops_reading_after_oversized_input(monkeypatch) -> None:
    from omnora import desktop_bridge

    raw = b"x" * (MAX_REQUEST_BYTES + 1) + b'{"id":10,"method":"health"}\n'
    source = io.TextIOWrapper(io.BytesIO(raw))
    destination_buffer = io.BytesIO()
    destination = io.TextIOWrapper(destination_buffer)
    monkeypatch.setattr(sys, "stdin", source)
    monkeypatch.setattr(sys, "stdout", destination)

    assert desktop_bridge.main() == 0
    destination.flush()
    result = json.loads(destination_buffer.getvalue())

    assert result["error"]["code"] == "invalid_request"


def test_bridge_handles_database_read_errors_without_exposing_details(monkeypatch) -> None:
    from omnora import desktop_bridge

    class BrokenDatabase:
        def __init__(self, _path: Path) -> None:
            raise sqlite3.OperationalError("private database detail")

    monkeypatch.setattr(desktop_bridge, "Database", BrokenDatabase)
    monkeypatch.setattr(
        desktop_bridge,
        "load_config",
        lambda: _config_at(Path("unavailable.sqlite3")),
    )

    response = json.loads(process_request(b'{"id":12,"method":"health"}'))

    assert response["ok"] is True
    assert response["result"]["database_initialized"] is False


def test_bridge_inspection_rejects_unsupported_params_and_missing_directories(
    tmp_path: Path,
) -> None:
    extra = json.loads(
        process_request(
            b'{"id":1,"method":"inspect_project","params":{"path":".","other":true}}'
        )
    )
    assert extra["ok"] is False
    assert extra["error"]["code"] == "invalid_request"

    request = json.dumps(
        {
            "id": 2,
            "method": "inspect_project",
            "params": {"path": str(tmp_path / "missing")},
        }
    ).encode()
    missing = json.loads(process_request(request))
    assert missing["ok"] is False
    assert missing["error"]["code"] == "invalid_request"
    assert missing["error"]["message"] == "Project path must be an existing directory."


def test_bridge_rejects_overlong_project_path() -> None:
    request = json.dumps(
        {
            "id": 13,
            "method": "inspect_project",
            "params": {"path": "x" * 4_097},
        }
    ).encode()

    response = json.loads(process_request(request))

    assert response["ok"] is False
    assert response["error"]["code"] == "invalid_request"


def test_bridge_rejects_non_object_json() -> None:
    response = json.loads(process_request(b"[]"))

    assert response["ok"] is False
    assert response["error"]["code"] == "invalid_request"


def test_bridge_rejects_invalid_method_and_params_types() -> None:
    bad_method = json.loads(process_request(b'{"id":14,"method":1}'))
    bad_params = json.loads(process_request(b'{"id":15,"method":"health","params":[]}'))

    assert bad_method["error"]["code"] == "invalid_request"
    assert bad_params["error"]["code"] == "invalid_request"


def test_bridge_rejects_invalid_utf8() -> None:
    response = json.loads(process_request(bytes([255])))

    assert response["ok"] is False
    assert response["error"]["code"] == "invalid_request"


def test_bridge_main_skips_blank_lines(monkeypatch) -> None:
    from omnora import desktop_bridge

    source = io.TextIOWrapper(io.BytesIO(bytes([10, 32, 32, 10])))
    destination_buffer = io.BytesIO()
    destination = io.TextIOWrapper(destination_buffer)
    monkeypatch.setattr(sys, "stdin", source)
    monkeypatch.setattr(sys, "stdout", destination)

    assert desktop_bridge.main() == 0
    destination.flush()

    assert destination_buffer.getvalue() == b""


def test_bridge_registers_initialized_project_without_touching_files(
    monkeypatch, tmp_path: Path
) -> None:
    from omnora import desktop_bridge

    database_path = tmp_path / "omnora.sqlite3"
    database = Database(database_path)
    database.initialize()
    project_path = tmp_path / "registered-project"
    project_path.mkdir()
    source = project_path / "main.py"
    source.write_text("print('hello')\n", encoding="utf-8")
    monkeypatch.setattr(desktop_bridge, "load_config", lambda: _config_at(database_path))

    request = json.dumps(
        {
            "id": "register",
            "method": "register_project",
            "params": {"path": str(project_path), "name": "  My Project  "},
        }
    ).encode()
    response = json.loads(process_request(request))

    assert response["ok"] is True
    assert response["result"]["id"] > 0
    assert response["result"]["name"] == "My Project"
    assert response["result"]["path"] == str(project_path.resolve())
    assert source.read_text(encoding="utf-8") == "print('hello')\n"

    dashboard = json.loads(process_request(b'{"id":2,"method":"dashboard"}'))
    assert dashboard["result"]["projects"] == 1

    duplicate = json.loads(process_request(request))
    assert duplicate["ok"] is False
    assert duplicate["error"]["code"] == "conflict"
    assert "already registered" in duplicate["error"]["message"]


def test_bridge_initializes_local_storage_only_when_requested(
    monkeypatch, tmp_path: Path
) -> None:
    from omnora import desktop_bridge

    database_path = tmp_path / "omnora.sqlite3"
    monkeypatch.setattr(desktop_bridge, "load_config", lambda: _config_at(database_path))

    health = json.loads(process_request(b'{"id":1,"method":"health"}'))
    assert health["result"]["database_initialized"] is False
    assert not database_path.exists()

    initialized = json.loads(process_request(b'{"id":2,"method":"initialize_storage"}'))
    assert initialized["ok"] is True
    assert initialized["result"]["database_initialized"] is True
    assert initialized["result"]["schema_version"] >= 3
    assert database_path.exists()

    health = json.loads(process_request(b'{"id":3,"method":"health"}'))
    assert health["result"]["database_initialized"] is True


def test_bridge_initialization_rejects_parameters_and_hides_failures(
    monkeypatch, tmp_path: Path
) -> None:
    from omnora import desktop_bridge

    invalid = json.loads(
        process_request(b'{"id":4,"method":"initialize_storage","params":{"path":"x"}}')
    )
    assert invalid["ok"] is False
    assert invalid["error"]["code"] == "invalid_request"

    class BrokenDatabase:
        def __init__(self, _path: Path) -> None:
            raise sqlite3.OperationalError("private database detail")

        def initialize(self) -> None:  # pragma: no cover - initialization fails first
            raise AssertionError("initialize should not run")

    monkeypatch.setattr(desktop_bridge, "Database", BrokenDatabase)
    monkeypatch.setattr(
        desktop_bridge,
        "load_config",
        lambda: _config_at(tmp_path / "unavailable.sqlite3"),
    )
    failed = json.loads(process_request(b'{"id":5,"method":"initialize_storage"}'))
    assert failed["ok"] is False
    assert failed["error"]["code"] == "operation_failed"
    assert "private database detail" not in json.dumps(failed)


def test_bridge_registration_requires_initialized_database(
    monkeypatch, tmp_path: Path
) -> None:
    from omnora import desktop_bridge

    database_path = tmp_path / "missing.sqlite3"
    project_path = tmp_path / "project"
    project_path.mkdir()
    monkeypatch.setattr(desktop_bridge, "load_config", lambda: _config_at(database_path))

    request = json.dumps(
        {"id": 20, "method": "register_project", "params": {"path": str(project_path)}}
    ).encode()
    response = json.loads(process_request(request))

    assert response["ok"] is False
    assert response["error"]["code"] == "not_initialized"
    assert not database_path.exists()


def test_bridge_registration_hides_database_open_errors(monkeypatch, tmp_path: Path) -> None:
    from omnora import desktop_bridge

    class BrokenDatabase:
        def __init__(self, _path: Path) -> None:
            raise sqlite3.OperationalError("private database detail")

    project_path = tmp_path / "project"
    project_path.mkdir()
    monkeypatch.setattr(desktop_bridge, "Database", BrokenDatabase)
    monkeypatch.setattr(
        desktop_bridge,
        "load_config",
        lambda: _config_at(tmp_path / "unavailable.sqlite3"),
    )

    request = json.dumps(
        {"id": 22, "method": "register_project", "params": {"path": str(project_path)}}
    ).encode()
    response = json.loads(process_request(request))

    assert response["ok"] is False
    assert response["error"]["code"] == "operation_failed"
    assert "private database detail" not in json.dumps(response)


def test_bridge_registration_rejects_missing_directory(monkeypatch, tmp_path: Path) -> None:
    from omnora import desktop_bridge

    database_path = tmp_path / "omnora.sqlite3"
    database = Database(database_path)
    database.initialize()
    monkeypatch.setattr(desktop_bridge, "load_config", lambda: _config_at(database_path))

    request = json.dumps(
        {
            "id": 21,
            "method": "register_project",
            "params": {"path": str(tmp_path / "missing")},
        }
    ).encode()
    response = json.loads(process_request(request))

    assert response["ok"] is False
    assert response["error"]["code"] == "invalid_request"
    assert "directory" in response["error"]["message"]


def test_bridge_registration_validates_parameters(tmp_path: Path) -> None:
    project_path = tmp_path / "project"
    project_path.mkdir()
    invalid_params = [
        {},
        {"path": "x" * 4_097},
        {"path": str(project_path), "name": 5},
        {"path": str(project_path), "name": "x" * 257},
        {"path": str(project_path), "shell": "not-allowed"},
    ]

    for index, params in enumerate(invalid_params):
        request = json.dumps(
            {"id": index, "method": "register_project", "params": params}
        ).encode()
        response = json.loads(process_request(request))
        assert response["ok"] is False
        assert response["error"]["code"] == "invalid_request"


def test_bridge_main_handles_multiple_requests_until_eof(
    monkeypatch, tmp_path: Path
) -> None:
    from omnora import desktop_bridge

    monkeypatch.setattr(
        desktop_bridge,
        "load_config",
        lambda: _config_at(tmp_path / "missing.sqlite3"),
    )
    source = io.TextIOWrapper(
        io.BytesIO(b'{"id":1,"method":"health"}\n{"id":2,"method":"health"}\n')
    )
    destination_buffer = io.BytesIO()
    destination = io.TextIOWrapper(destination_buffer)
    monkeypatch.setattr(sys, "stdin", source)
    monkeypatch.setattr(sys, "stdout", destination)

    assert desktop_bridge.main() == 0
    destination.flush()
    responses = [
        json.loads(line) for line in destination_buffer.getvalue().splitlines()
    ]

    assert [item["id"] for item in responses] == [1, 2]
    assert all(item["ok"] is True for item in responses)


def test_bridge_process_starts_and_exits_cleanly() -> None:
    raw = b'{"id":1,"method":"health"}\n{"id":2,"method":"unknown"}\n'
    completed = subprocess.run(
        [sys.executable, "-u", "-m", "omnora.desktop_bridge"],
        input=raw,
        capture_output=True,
        check=False,
        timeout=30,
    )

    assert completed.returncode == 0
    responses = [json.loads(line) for line in completed.stdout.splitlines()]
    assert [item["id"] for item in responses] == [1, 2]
    assert responses[0]["ok"] is True
    assert responses[1]["error"]["code"] == "invalid_request"
