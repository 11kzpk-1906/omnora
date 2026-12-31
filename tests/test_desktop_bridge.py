from __future__ import annotations

import json
from pathlib import Path

from omnora.desktop_bridge import MAX_REQUEST_BYTES, process_request


def test_bridge_health_returns_local_status_without_initializing_database(
    monkeypatch, tmp_path: Path
) -> None:
    from omnora import desktop_bridge

    monkeypatch.setattr(
        desktop_bridge,
        "load_config",
        lambda: type("Config", (), {"database_path": tmp_path / "missing.sqlite3"})(),
    )

    response = json.loads(process_request(b'{"id":"health-1","method":"health"}'))

    assert response["id"] == "health-1"
    assert response["ok"] is True
    assert response["result"]["status"] == "healthy"
    assert response["result"]["database_initialized"] is False
    assert not (tmp_path / "missing.sqlite3").exists()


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
