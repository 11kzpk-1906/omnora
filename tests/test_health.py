"""Tests for the combined project health report."""

from pathlib import Path

from omnora.intelligence.health import analyze_project_health


def test_combines_inventory_and_python_signals(tmp_path: Path) -> None:
    source = (
        "def calculate(value):\n"
        "    result = value + 1\n"
        "    result = result * 2\n"
        "    if result > 10:\n"
        "        result = result - 1\n"
        "    return result  # TODO: review threshold\n"
    )
    (tmp_path / "one.py").write_text(source, encoding="utf-8")
    (tmp_path / "two.py").write_text(source.replace("calculate", "compute"), encoding="utf-8")

    report = analyze_project_health(tmp_path)

    assert report.source_files == 2
    assert report.python_files == 2
    assert report.python_functions == 2
    assert report.total_lines > 0
    assert report.todo_markers == 2
    assert report.recommendations
    assert all(item.priority in {"review", "informational"} for item in report.recommendations)


def test_empty_project_has_no_recommendations(tmp_path: Path) -> None:
    report = analyze_project_health(tmp_path)

    assert report.source_files == 0
    assert report.python_files == 0
    assert report.duplicate_groups == 0
    assert report.recommendations == ()
