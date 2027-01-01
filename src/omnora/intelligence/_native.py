"""Optional native acceleration with a fully supported Python fallback."""

from __future__ import annotations

import sys
from collections.abc import Callable
from functools import lru_cache
from importlib import import_module
from types import ModuleType
from typing import cast

SourceSummary = tuple[int, int, int, int]


def _python_count_markers(content: str) -> tuple[int, int]:
    """Reference implementation; preserves Python Unicode semantics."""
    normalized = content.upper()
    return normalized.count("TODO"), normalized.count("FIXME")


def _python_summarize_source(content: str) -> SourceSummary:
    """Reference source-inventory summary; preserves Unicode semantics."""
    lines = content.splitlines()
    normalized = content.upper()
    return (
        len(lines),
        sum(1 for line in lines if not line.strip()),
        normalized.count("TODO"),
        normalized.count("FIXME"),
    )


@lru_cache(maxsize=1)
def _import_native_module() -> ModuleType | None:
    try:
        return import_module("omnora_native")
    except (ImportError, OSError):
        return None


def _native_module() -> ModuleType | None:
    """Return an already-loaded or importable extension module, if present."""
    existing = sys.modules.get("omnora_native")
    if existing is not None:
        return existing
    return _import_native_module()


def _ascii_input(content: str, raw_bytes: bytes | None) -> bytes | None:
    if raw_bytes is not None:
        return raw_bytes if raw_bytes.isascii() else None
    return content.encode("ascii") if content.isascii() else None


def count_markers(
    content: str,
    *,
    raw_bytes: bytes | None = None,
) -> tuple[int, int]:
    """Count markers, using Rust for ASCII input when the extension is installed.

    The inspector passes its already-read bytes to avoid an extra encoding
    allocation. Callers without raw bytes still get the same optional path.
    """
    native_module = _native_module()
    if native_module is not None:
        native_input = _ascii_input(content, raw_bytes)
        if native_input is not None:
            count_ascii_markers = cast(
                Callable[[bytes], tuple[int, int] | None] | None,
                getattr(native_module, "count_ascii_markers", None),
            )
            if callable(count_ascii_markers):
                native_result = count_ascii_markers(native_input)
                if native_result is not None:
                    return native_result

    return _python_count_markers(content)


def summarize_source(
    content: str,
    *,
    raw_bytes: bytes | None = None,
) -> SourceSummary:
    """Summarize line, blank-line, and marker counts for source inventory.

    ASCII input uses Rust when the optional extension is installed. Non-ASCII
    input always uses the Python reference so Unicode semantics are preserved.
    """
    native_module = _native_module()
    if native_module is not None:
        native_input = _ascii_input(content, raw_bytes)
        if native_input is not None:
            summarize_ascii_source = cast(
                Callable[[bytes], SourceSummary | None] | None,
                getattr(native_module, "summarize_ascii_source", None),
            )
            if callable(summarize_ascii_source):
                native_result = summarize_ascii_source(native_input)
                if native_result is not None:
                    return native_result

    return _python_summarize_source(content)


def native_status() -> str:
    """Return a short, read-only description of optional native acceleration."""
    native_module = _native_module()
    if native_module is None:
        return "Not installed (Python fallback active)"
    version = getattr(native_module, "__version__", "unknown")
    api_version = getattr(native_module, "API_VERSION", None)
    if isinstance(api_version, int):
        return f"Available (v{version}, API {api_version})"
    return f"Available (v{version})"
