"""Contract tests executed by the optional Rust CI job."""

from __future__ import annotations

import pytest

from omnora.intelligence._native import count_markers

native = pytest.importorskip("omnora_native")


def test_native_marker_counts_match_python_reference_for_ascii() -> None:
    source = "TODO todo ToDo FIXME fixme"
    expected = (source.upper().count("TODO"), source.upper().count("FIXME"))
    assert native.count_ascii_markers(source.encode("ascii")) == expected
    assert count_markers(source) == expected


def test_native_extension_declines_non_ascii_input() -> None:
    assert native.count_ascii_markers("TODO café".encode("utf-8")) is None
    assert count_markers("TODO café") == (1, 0)
