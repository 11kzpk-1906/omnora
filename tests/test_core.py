"""Tests for OMNORA's local-first core foundations."""

from pathlib import Path

import pytest

from omnora.core.config import OmnoraConfig, load_config
from omnora.core.database import Database
from omnora.core.events import Event, EventBus
from omnora.core.logging import configure_logging
from omnora.core.registry import ModuleDescriptor, ModuleRegistry


def test_missing_config_uses_safe_defaults(tmp_path: Path) -> None:
    config = load_config(tmp_path / "missing.toml")
    assert config == OmnoraConfig()


def test_config_loads_and_validates_values(tmp_path: Path) -> None:
    config_file = tmp_path / "config.toml"
    config_file.write_text(
        '[general]\nlog_level = "debug"\n'
        '[storage]\ndatabase_path = "~/omnora-test.db"\n'
        '[workspaces]\npaths = ["~/code", "./sandbox"]\n',
        encoding="utf-8",
    )
    config = load_config(config_file)
    assert config.log_level == "DEBUG"
    assert config.database_path == Path("~/omnora-test.db").expanduser()
    assert len(config.workspace_paths) == 2


def test_config_rejects_invalid_log_level(tmp_path: Path) -> None:
    config_file = tmp_path / "bad.toml"
    config_file.write_text('[general]\nlog_level = "LOUD"\n', encoding="utf-8")
    with pytest.raises(ValueError, match="log_level"):
        load_config(config_file)


def test_database_initialization_is_idempotent(tmp_path: Path) -> None:
    database = Database(tmp_path / "data" / "omnora.db")
    database.initialize()
    database.initialize()
    assert database.schema_version() == 3


def test_event_bus_publish_and_unsubscribe() -> None:
    bus = EventBus()
    received: list[Event] = []
    unsubscribe = bus.subscribe("project.scanned", received.append)
    event = Event("project.scanned", {"files": 3})
    assert bus.publish(event) == 1
    unsubscribe()
    assert bus.publish(event) == 0
    assert received == [event]


def test_module_registry_checks_api_and_duplicates() -> None:
    registry = ModuleRegistry(api_version=1)
    module = ModuleDescriptor("code-insights", "0.1.0", "Code insights")
    registry.register(module)
    assert registry.get("code-insights") == module
    with pytest.raises(ValueError, match="already registered"):
        registry.register(module)
    with pytest.raises(ValueError, match="requires API"):
        registry.register(ModuleDescriptor("future", "1.0", "Future", api_version=2))


def test_logging_rejects_unknown_level() -> None:
    with pytest.raises(ValueError, match="Unsupported log level"):
        configure_logging("LOUD")


def test_database_refuses_newer_schema(tmp_path: Path) -> None:
    import sqlite3

    database_path = tmp_path / "future.db"
    with sqlite3.connect(database_path) as connection:
        connection.execute(
            "CREATE TABLE omnora_metadata (key TEXT PRIMARY KEY, value TEXT NOT NULL)"
        )
        connection.execute(
            "INSERT INTO omnora_metadata (key, value) VALUES ('schema_version', '99')"
        )

    with pytest.raises(RuntimeError, match="refusing to downgrade"):
        Database(database_path).initialize()



def test_sentry_is_disabled_without_explicit_dsn(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from omnora.core.telemetry import init_sentry

    monkeypatch.delenv("SENTRY_DSN", raising=False)

    assert init_sentry() is False


def test_sentry_keeps_ai_content_out_of_telemetry(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from types import SimpleNamespace

    from omnora.core.telemetry import init_sentry

    captured: dict[str, object] = {}

    def fake_init(**kwargs: object) -> None:
        captured.update(kwargs)

    monkeypatch.setenv("SENTRY_DSN", "https://public@example.ingest.sentry.io/1")
    monkeypatch.setenv("OMNORA_SENTRY_TRACES_SAMPLE_RATE", "1.0")
    monkeypatch.setattr(
        "omnora.core.telemetry.import_module",
        lambda name: SimpleNamespace(init=fake_init),
    )

    assert init_sentry() is True
    assert captured["traces_sample_rate"] == 1.0
    assert captured["send_default_pii"] is False
    assert captured["data_collection"] == {
        "gen_ai": {"inputs": False, "outputs": False}
    }
