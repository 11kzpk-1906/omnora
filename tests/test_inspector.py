"""Tests for the bounded source-tree inspector."""

from pathlib import Path

import pytest

from omnora.intelligence.inspector import inspect_project


def test_inspects_supported_source_files(tmp_path: Path) -> None:
    (tmp_path / "main.py").write_text("print('hello')\n\n# TODO: improve\n", encoding="utf-8")
    (tmp_path / "app.ts").write_text("const value = 1; // FIXME\n", encoding="utf-8")
    (tmp_path / "notes.txt").write_text("not source\n", encoding="utf-8")

    report = inspect_project(tmp_path)
    assert report.files_analyzed == 2
    assert report.lines_total == 4
    assert report.blank_lines == 1
    assert report.todo_markers == 2
    assert dict(report.extension_counts) == {".py": 1, ".ts": 1}


def test_marker_count_preserves_unicode_fallback(tmp_path: Path) -> None:
    (tmp_path / "unicode.py").write_text(
        "# TODO: café\n# FIXME: naïve\n", encoding="utf-8"
    )

    report = inspect_project(tmp_path)

    assert report.todo_markers == 2


def test_skips_generated_directories(tmp_path: Path) -> None:
    (tmp_path / ".git").mkdir()
    (tmp_path / ".git" / "hidden.py").write_text("TODO", encoding="utf-8")
    (tmp_path / "node_modules").mkdir()
    (tmp_path / "node_modules" / "vendor.js").write_text("TODO", encoding="utf-8")
    (tmp_path / "src").mkdir()
    (tmp_path / "src" / "visible.py").write_text("pass\n", encoding="utf-8")

    report = inspect_project(tmp_path)
    assert report.files_analyzed == 1
    assert report.todo_markers == 0


def test_respects_file_and_size_limits(tmp_path: Path) -> None:
    (tmp_path / "a.py").write_text("a\n", encoding="utf-8")
    (tmp_path / "b.py").write_text("b\n", encoding="utf-8")
    (tmp_path / "large.py").write_text("x" * 30, encoding="utf-8")

    report = inspect_project(tmp_path, max_files=1, max_file_bytes=20)
    assert report.files_analyzed == 1
    assert report.files_skipped == 2


def test_respects_aggregate_byte_budget(tmp_path: Path) -> None:
    first_file = tmp_path / "a.py"
    first_file.write_text("a\n", encoding="utf-8")
    (tmp_path / "b.py").write_text("b\n", encoding="utf-8")

    # Use the on-disk size because Windows text mode translates newlines.
    report = inspect_project(
        tmp_path, max_total_bytes=first_file.stat().st_size
    )

    assert report.files_analyzed == 1
    assert report.files_skipped == 1
    assert report.lines_total == 1


def test_rejects_missing_or_non_directory_path(tmp_path: Path) -> None:
    with pytest.raises(FileNotFoundError):
        inspect_project(tmp_path / "missing")
    file_path = tmp_path / "file.py"
    file_path.write_text("pass", encoding="utf-8")
    with pytest.raises(NotADirectoryError):
        inspect_project(file_path)


def test_rejects_non_positive_limits(tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="positive"):
        inspect_project(tmp_path, max_files=0)
    with pytest.raises(ValueError, match="positive"):
        inspect_project(tmp_path, max_total_bytes=0)


def test_skips_oversized_and_undecodable_files(tmp_path: Path) -> None:
    (tmp_path / "app.py").write_text("x = 1\n", encoding="utf-8")
    oversized = inspect_project(tmp_path, max_file_bytes=2)
    assert oversized.files_analyzed == 0
    assert oversized.files_skipped == 1

    binary_dir = tmp_path / "binary"
    binary_dir.mkdir()
    (binary_dir / "bad.py").write_bytes(b"\xff\xfe")
    undecodable = inspect_project(binary_dir)
    assert undecodable.files_analyzed == 0
    assert undecodable.files_skipped == 1
