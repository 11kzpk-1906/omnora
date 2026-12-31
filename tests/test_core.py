"""Tests for OMNORA's local-first core foundations."""

import os
import stat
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


def test_registry_rejects_bad_names_and_filters_enabled() -> None:
    registry = ModuleRegistry()
    with pytest.raises(ValueError, match="trimmed"):
        registry.register(ModuleDescriptor("", "1.0", "Empty"))
    with pytest.raises(ValueError, match="trimmed"):
        registry.register(ModuleDescriptor(" padded ", "1.0", "Padded"))

    registry.register(ModuleDescriptor("zeta", "1.0", "Z", enabled=False))
    registry.register(ModuleDescriptor("alpha", "1.0", "A"))
    assert [m.name for m in registry.list_modules()] == ["alpha", "zeta"]
    assert [m.name for m in registry.list_modules(enabled_only=True)] == ["alpha"]
    assert registry.get("missing") is None


def test_event_bus_rejects_blank_name_and_double_unsubscribe() -> None:
    bus = EventBus()
    with pytest.raises(ValueError, match="cannot be empty"):
        bus.subscribe("  ", lambda event: None)

    received: list[Event] = []
    unsubscribe = bus.subscribe("ping", received.append)
    assert bus.publish(Event("ping")) == 1
    unsubscribe()
    unsubscribe()
    assert bus.publish(Event("ping")) == 0
    assert len(received) == 1


def test_config_rejects_unknown_nested_keys_and_oversized_files(
    tmp_path: Path,
) -> None:
    unknown_key = tmp_path / "unknown-key.toml"
    unknown_key.write_text("[general]\\nverbosity = 'verbose'\\n", encoding="utf-8")
    with pytest.raises(ValueError, match="Unknown configuration key"):
        load_config(unknown_key)

    oversized = tmp_path / "oversized.toml"
    oversized.write_text("# " + "x" * 1_000_001, encoding="utf-8")
    with pytest.raises(ValueError, match="size limit"):
        load_config(oversized)


def test_database_file_permissions_are_private_on_posix(tmp_path: Path) -> None:
    if os.name == "nt":
        pytest.skip("POSIX mode bits are not enforced on Windows.")

    database_path = tmp_path / "private" / "omnora.sqlite3"
    Database(database_path).initialize()

    assert stat.S_IMODE(database_path.stat().st_mode) & 0o077 == 0


def test_config_rejects_malformed_files(tmp_path: Path) -> None:
    broken = tmp_path / "broken.toml"
    broken.write_text("[general\n", encoding="utf-8")
    with pytest.raises(ValueError, match="Unable to read OMNORA config"):
        load_config(broken)

    unknown = tmp_path / "unknown.toml"
    unknown.write_text("[bogus]\nvalue = 1\n", encoding="utf-8")
    with pytest.raises(ValueError, match="Unknown configuration section"):
        load_config(unknown)

    scalar_section = tmp_path / "scalar.toml"
    scalar_section.write_text("general = 1\n", encoding="utf-8")
    with pytest.raises(ValueError, match="must be TOML tables"):
        load_config(scalar_section)

    bad_db_path = tmp_path / "bad-db.toml"
    bad_db_path.write_text("[storage]\ndatabase_path = 1\n", encoding="utf-8")
    with pytest.raises(ValueError, match="database_path must be a string"):
        load_config(bad_db_path)

    bad_paths = tmp_path / "bad-paths.toml"
    bad_paths.write_text("[workspaces]\npaths = [1]\n", encoding="utf-8")
    with pytest.raises(ValueError, match="paths must be an array of strings"):
        load_config(bad_paths)


def test_config_platform_directories(tmp_path: Path, monkeypatch) -> None:
    from omnora.core import config

    monkeypatch.setattr(config.os, "name", "posix")
    monkeypatch.setattr(Path, "home", staticmethod(lambda: tmp_path))

    monkeypatch.setattr(config.sys, "platform", "darwin")
    assert "Application Support" in config.get_config_dir().parts
    assert "Application Support" in config.get_data_dir().parts

    monkeypatch.setattr(config.sys, "platform", "linux")
    monkeypatch.delenv("XDG_CONFIG_HOME", raising=False)
    monkeypatch.delenv("XDG_DATA_HOME", raising=False)
    assert config.get_config_dir().parts[-2:] == (".config", "omnora")
    assert config.get_data_dir().parts[-3:] == (".local", "share", "omnora")


def test_database_validation_guards(tmp_path: Path) -> None:
    database_path = tmp_path / "data" / "omnora.sqlite3"
    database = Database(database_path)
    assert database.schema_version() == 0

    with pytest.raises(RuntimeError, match="not initialized"):
        database.list_project_snapshots(tmp_path)

    database.initialize()
    with pytest.raises(ValueError, match="existing directory"):
        database.register_project(tmp_path / "missing")
    file_path = tmp_path / "file.txt"
    file_path.write_text("x", encoding="utf-8")
    with pytest.raises(ValueError, match="existing directory"):
        database.register_project(file_path)

    for bad_id in (0, -1, True):
        with pytest.raises(ValueError, match="positive integer"):
            database.remove_registered_project(bad_id)

    with pytest.raises(ValueError, match="valid JSON"):
        database.save_project_snapshot(tmp_path, "not json")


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
