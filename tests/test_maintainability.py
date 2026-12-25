"""Tests for explainable Python maintainability analysis."""

from pathlib import Path

import pytest

from omnora.intelligence.maintainability import analyze_python_project


def test_reports_structure_and_long_function(tmp_path: Path) -> None:
    body = "def example(a, b, c, d, e, f):\n" + "".join(
        f"    value_{i} = {i}\n" for i in range(55)
    ) + "    return value_54\n"
    (tmp_path / "sample.py").write_text(
        "class Sample:\n    pass\n\n" + body, encoding="utf-8"
    )

    report = analyze_python_project(tmp_path)
    assert report.files_analyzed == 1
    assert report.classes == 1
    assert report.functions == 1
    assert any("spans" in item.message for item in report.findings)
    assert any("parameters" in item.message for item in report.findings)


def test_reports_complexity_and_skips_syntax_errors(tmp_path: Path) -> None:
    (tmp_path / "complex.py").write_text(
        "def choose(a):\n"
        + "".join(f"    if a == {i}:\n        return {i}\n" for i in range(12)),
        encoding="utf-8",
    )
    (tmp_path / "broken.py").write_text("def broken(:\n", encoding="utf-8")
    report = analyze_python_project(tmp_path)
    assert report.syntax_errors == 1
    assert report.files_skipped == 1
    assert any("complexity" in item.message for item in report.findings)


def test_respects_limits_and_validates_thresholds(tmp_path: Path) -> None:
    (tmp_path / "a.py").write_text("pass\n", encoding="utf-8")
    (tmp_path / "b.py").write_text("pass\n", encoding="utf-8")
    report = analyze_python_project(tmp_path, max_files=1)
    assert report.files_analyzed == 1
    assert report.files_skipped == 1
    with pytest.raises(ValueError, match="positive"):
        analyze_python_project(tmp_path, complexity_threshold=0)


def test_rejects_invalid_project_path(tmp_path: Path) -> None:
    with pytest.raises(FileNotFoundError):
        analyze_python_project(tmp_path / "missing")
    file_path = tmp_path / "file.py"
    file_path.write_text("pass", encoding="utf-8")
    with pytest.raises(NotADirectoryError):
        analyze_python_project(file_path)
