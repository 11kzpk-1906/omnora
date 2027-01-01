"""Contract tests executed by the optional Rust CI job."""

from __future__ import annotations

import pytest

from omnora.intelligence._native import count_markers, summarize_source

native = pytest.importorskip("omnora_native")


def _python_reference(source: str) -> tuple[int, int, int, int]:
    lines = source.splitlines()
    return (
        len(lines),
        sum(1 for line in lines if not line.strip()),
        source.upper().count("TODO"),
        source.upper().count("FIXME"),
    )


def test_native_extension_reports_version_and_api() -> None:
    assert isinstance(native.__version__, str)
    assert native.__version__
    assert isinstance(native.API_VERSION, int)
    assert native.API_VERSION >= 1


def test_native_marker_counts_match_python_reference_for_ascii() -> None:
    source = "TODO todo ToDo FIXME fixme"
    expected = (source.upper().count("TODO"), source.upper().count("FIXME"))
    assert native.count_ascii_markers(source.encode("ascii")) == expected
    assert count_markers(source) == expected


@pytest.mark.parametrize(
    "source",
    [
        "",
        "print('hello')\n",
        "\n\n",
        "a\n\nb",
        "a\r\nb\r\n",
        "a\r\r\nb\x0bc\x0cd\x1ce\x1df\x1eg\x1fh",
        " \t \nTODO todo FIXME fixme\n",
    ],
)
def test_native_source_summary_matches_python_reference(source: str) -> None:
    expected = _python_reference(source)
    raw_source = source.encode("ascii")
    assert native.summarize_ascii_source(raw_source) == expected
    assert summarize_source(source, raw_bytes=raw_source) == expected


def test_native_extension_declines_non_ascii_input() -> None:
    assert native.count_ascii_markers("TODO café".encode()) is None
    assert native.summarize_ascii_source("TODO café\n".encode()) is None
    assert count_markers("TODO café") == (1, 0)
    assert summarize_source("TODO café\n\n") == (2, 1, 1, 0)
