"""Tests for the optional native accelerator's Python fallback."""

from __future__ import annotations

import builtins
import sys
from types import ModuleType

from omnora.intelligence._native import count_markers


def test_marker_count_falls_back_when_extension_is_not_installed(
    monkeypatch,
) -> None:
    original_import = builtins.__import__

    def without_native(name, *args, **kwargs):
        if name == "omnora_native":
            raise ImportError("native extension unavailable")
        return original_import(name, *args, **kwargs)

    monkeypatch.setattr(builtins, "__import__", without_native)
    assert count_markers("todo TODO fixme FIXME") == (2, 2)


def test_non_ascii_source_uses_python_unicode_semantics() -> None:
    assert count_markers("TODO café FIXME") == (1, 1)
    assert count_markers("to\u0064o ß") == (1, 0)
def test_uses_installed_native_extension_for_ascii_input(monkeypatch) -> None:
    native = ModuleType("omnora_native")
    native.count_ascii_markers = lambda content: (3, 2)
    monkeypatch.setitem(sys.modules, "omnora_native", native)

    assert count_markers("TODO FIXME") == (3, 2)


def test_falls_back_if_native_extension_declines_input(monkeypatch) -> None:
    native = ModuleType("omnora_native")
    native.count_ascii_markers = lambda content: None
    monkeypatch.setitem(sys.modules, "omnora_native", native)

    assert count_markers("TODO FIXME") == (1, 1)

