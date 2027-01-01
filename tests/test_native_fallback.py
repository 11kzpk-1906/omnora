"""Tests for the optional native accelerator's Python fallback."""

from __future__ import annotations

import sys
from pathlib import Path
from types import ModuleType

from omnora.core.diagnostics import run_diagnostics
from omnora.intelligence import _native
from omnora.intelligence._native import count_markers, native_status, summarize_source


def test_marker_count_falls_back_when_extension_is_not_installed(
    monkeypatch,
) -> None:
    monkeypatch.delitem(sys.modules, "omnora_native", raising=False)
    monkeypatch.setattr(_native, "_import_native_module", lambda: None)

    assert count_markers("todo TODO fixme FIXME") == (2, 2)


def test_import_probe_returns_none_when_extension_is_unavailable(
    monkeypatch,
) -> None:
    monkeypatch.delitem(sys.modules, "omnora_native", raising=False)

    def unavailable(_name: str) -> ModuleType:
        raise ImportError("native extension unavailable")

    monkeypatch.setattr(_native, "import_module", unavailable)
    _native._import_native_module.cache_clear()
    try:
        assert _native._import_native_module() is None
    finally:
        _native._import_native_module.cache_clear()


def test_non_ascii_source_uses_python_unicode_semantics() -> None:
    assert count_markers("TODO café FIXME") == (1, 1)
    assert count_markers("to\u0064o ß") == (1, 0)
    assert summarize_source("TODO café\n\nFIXME") == (3, 1, 1, 1)
    assert summarize_source("first\u2028second") == (2, 0, 0, 0)
    assert summarize_source(
        "TODO café", raw_bytes="TODO café".encode()
    ) == (1, 0, 1, 0)


def test_summary_falls_back_when_extension_is_not_installed(
    monkeypatch,
) -> None:
    monkeypatch.delitem(sys.modules, "omnora_native", raising=False)
    monkeypatch.setattr(_native, "_import_native_module", lambda: None)

    assert summarize_source("a\n\nb\n") == (3, 1, 0, 0)


def test_uses_installed_native_extension_for_ascii_input(monkeypatch) -> None:
    native = ModuleType("omnora_native")
    native.count_ascii_markers = lambda content: (3, 2)
    native.summarize_ascii_source = lambda content: (7, 4, 3, 2)
    monkeypatch.setitem(sys.modules, "omnora_native", native)

    assert count_markers("TODO FIXME") == (3, 2)
    assert summarize_source("TODO FIXME") == (7, 4, 3, 2)


def test_falls_back_if_native_extension_declines_input(monkeypatch) -> None:
    native = ModuleType("omnora_native")
    native.count_ascii_markers = lambda content: None
    native.summarize_ascii_source = lambda content: None
    monkeypatch.setitem(sys.modules, "omnora_native", native)

    assert count_markers("TODO FIXME") == (1, 1)
    assert summarize_source("TODO FIXME\n\n") == (2, 1, 1, 1)


def test_falls_back_if_native_extension_is_incomplete(monkeypatch) -> None:
    native = ModuleType("omnora_native")
    monkeypatch.setitem(sys.modules, "omnora_native", native)

    assert count_markers("TODO") == (1, 0)
    assert summarize_source("TODO") == (1, 0, 1, 0)


def test_native_status_reports_missing_and_installed_details(monkeypatch) -> None:
    monkeypatch.setattr(_native, "_native_module", lambda: None)
    assert native_status() == "Not installed (Python fallback active)"

    native = ModuleType("omnora_native")
    native.__version__ = "0.1.0"
    native.API_VERSION = 1
    monkeypatch.setattr(_native, "_native_module", lambda: native)
    assert native_status() == "Available (v0.1.0, API 1)"

    del native.API_VERSION
    assert native_status() == "Available (v0.1.0)"


def test_diagnostics_reports_native_acceleration_status(
    monkeypatch, tmp_path: Path
) -> None:
    monkeypatch.setattr(_native, "_native_module", lambda: None)

    results = {item.name: item for item in run_diagnostics(tmp_path)}
    native_result = results["Native acceleration"]
    assert native_result.status == "ok"
    assert native_result.details == "Not installed (Python fallback active)"
