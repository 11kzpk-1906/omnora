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


def test_respects_aggregate_byte_budget(tmp_path: Path) -> None:
    first_file = tmp_path / "a.py"
    first_file.write_text("x = 1\n", encoding="utf-8")
    (tmp_path / "b.py").write_text("y = 2\n", encoding="utf-8")

    # Use the on-disk size because Windows text mode translates newlines.
    report = analyze_python_project(
        tmp_path, max_total_bytes=first_file.stat().st_size
    )

    assert report.files_analyzed == 1
    assert report.files_skipped == 1


def test_rejects_invalid_project_path(tmp_path: Path) -> None:
    with pytest.raises(FileNotFoundError):
        analyze_python_project(tmp_path / "missing")
    file_path = tmp_path / "file.py"
    file_path.write_text("pass", encoding="utf-8")
    with pytest.raises(NotADirectoryError):
        analyze_python_project(file_path)


def test_complexity_counts_boolops_and_match_cases(tmp_path: Path) -> None:
    boolop_body = "\n".join(
        "    if a and b and c and d:\n        return 1" for _ in range(5)
    )
    (tmp_path / "boolops.py").write_text(
        f"def check(a, b, c, d):\n{boolop_body}\n    return 0\n", encoding="utf-8"
    )
    cases = "\n".join(f"        case {index}: pass" for index in range(12))
    (tmp_path / "switch.py").write_text(
        f"def route(value):\n    match value:\n{cases}\n", encoding="utf-8"
    )

    report = analyze_python_project(tmp_path)
    complexity = [
        item for item in report.findings if "branch complexity" in item.message
    ]
    assert {item.subject for item in complexity} == {"check", "route"}


def test_vararg_and_kwarg_count_toward_parameters(tmp_path: Path) -> None:
    (tmp_path / "params.py").write_text(
        "def wide(a, b, c, d, *args, **kwargs):\n    return a\n", encoding="utf-8"
    )
    report = analyze_python_project(tmp_path)
    assert any("parameters" in item.message for item in report.findings)


def test_skips_oversized_and_undecodable_files(tmp_path: Path) -> None:
    (tmp_path / "app.py").write_text("x = 1\n", encoding="utf-8")
    oversized = analyze_python_project(tmp_path, max_file_bytes=2)
    assert oversized.files_analyzed == 0
    assert oversized.files_skipped == 1

    binary_dir = tmp_path / "binary"
    binary_dir.mkdir()
    (binary_dir / "bad.py").write_bytes(b"\xff\xfe")
    undecodable = analyze_python_project(binary_dir)
    assert undecodable.files_analyzed == 0
    assert undecodable.files_skipped == 1
