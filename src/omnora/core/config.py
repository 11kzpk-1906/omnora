"""Small, dependency-free configuration system."""

from __future__ import annotations

import os
import sys
import tomllib
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

MAX_CONFIG_BYTES = 1_000_000


def get_config_dir() -> Path:
    """Return the platform-appropriate per-user configuration directory."""
    if os.name == "nt":
        root = os.environ.get("APPDATA")
        return Path(root) / "OMNORA" if root else Path.home() / "AppData" / "Roaming" / "OMNORA"
    if sys.platform == "darwin":
        return Path.home() / "Library" / "Application Support" / "OMNORA"
    root = os.environ.get("XDG_CONFIG_HOME")
    return Path(root) / "omnora" if root else Path.home() / ".config" / "omnora"


def get_data_dir() -> Path:
    """Return the platform-appropriate per-user data directory."""
    if os.name == "nt":
        root = os.environ.get("LOCALAPPDATA") or os.environ.get("APPDATA")
        return Path(root) / "OMNORA" if root else Path.home() / "AppData" / "Local" / "OMNORA"
    if sys.platform == "darwin":
        return Path.home() / "Library" / "Application Support" / "OMNORA"
    root = os.environ.get("XDG_DATA_HOME")
    return Path(root) / "omnora" if root else Path.home() / ".local" / "share" / "omnora"


@dataclass(frozen=True, slots=True)
class OmnoraConfig:
    """Validated settings; defaults never require network access."""

    log_level: str = "INFO"
    database_path: Path = field(default_factory=lambda: get_data_dir() / "omnora.sqlite3")
    workspace_paths: tuple[Path, ...] = ()


def load_config(path: Path | str | None = None) -> OmnoraConfig:
    """Load TOML settings, or return safe defaults when no file exists."""
    config_path = Path(path) if path is not None else get_config_dir() / "config.toml"
    if not config_path.exists():
        return OmnoraConfig()

    try:
        with config_path.open("rb") as stream:
            content = stream.read(MAX_CONFIG_BYTES + 1)
    except OSError as exc:
        raise ValueError(f"Unable to read OMNORA config at {config_path}: {exc}") from exc

    if len(content) > MAX_CONFIG_BYTES:
        raise ValueError(
            f"OMNORA config exceeds the {MAX_CONFIG_BYTES}-byte size limit."
        )

    try:
        raw: dict[str, Any] = tomllib.loads(content.decode("utf-8"))
    except (UnicodeError, tomllib.TOMLDecodeError, RecursionError) as exc:
        raise ValueError(f"Unable to read OMNORA config at {config_path}: {exc}") from exc

    unknown = set(raw) - {"general", "storage", "workspaces"}
    if unknown:
        raise ValueError(f"Unknown configuration section(s): {', '.join(sorted(unknown))}")

    general = raw.get("general", {})
    storage = raw.get("storage", {})
    workspaces = raw.get("workspaces", {})
    if not all(isinstance(section, dict) for section in (general, storage, workspaces)):
        raise ValueError("Configuration sections must be TOML tables.")

    allowed_keys = {
        "general": {"log_level"},
        "storage": {"database_path"},
        "workspaces": {"paths"},
    }
    for section_name, section_values in (
        ("general", general),
        ("storage", storage),
        ("workspaces", workspaces),
    ):
        unknown_keys = set(section_values) - allowed_keys[section_name]
        if unknown_keys:
            names = ", ".join(sorted(unknown_keys))
            raise ValueError(
                f"Unknown configuration key(s) in [{section_name}]: {names}"
            )

    log_level = general.get("log_level", "INFO")
    if not isinstance(log_level, str) or log_level.upper() not in {
        "DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"
    }:
        raise ValueError("general.log_level must be DEBUG, INFO, WARNING, ERROR, or CRITICAL.")

    database_value = storage.get("database_path")
    if database_value is not None and not isinstance(database_value, str):
        raise ValueError("storage.database_path must be a string.")

    workspace_values = workspaces.get("paths", [])
    if not isinstance(workspace_values, list) or not all(
        isinstance(item, str) for item in workspace_values
    ):
        raise ValueError("workspaces.paths must be an array of strings.")

    return OmnoraConfig(
        log_level=log_level.upper(),
        database_path=Path(database_value).expanduser()
        if database_value
        else OmnoraConfig().database_path,
        workspace_paths=tuple(Path(item).expanduser() for item in workspace_values),
    )
