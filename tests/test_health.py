"""Tests for the combined project health report."""

import json
from pathlib import Path

from omnora.intelligence.health import (
    build_project_health_report,
    project_health_to_dict,
    project_health_to_sarif,
)


def test_combines_inventory_and_python_signals(tmp_path: Path) -> None:
    source = (
        "# TODO: review this module\n"
        "def calculate_total(items):\n"
        "    result = 0\n"
        "    for item in items:\n"
        "        result += item.value\n"
        "    if result > 100:\n"
        "        result = result * 0.9\n"
        "    return result\n"
        "\n"
        "def compute_amount(products):\n"
        "    amount = 5\n"
        "    for product in products:\n"
        "        amount += product.value\n"
        "    if amount > 200:\n"
        "        amount = amount * 0.8\n"
        "    return amount\n"
    )
    (tmp_path / "billing.py").write_text(source, encoding="utf-8")
    (tmp_path / "app.ts").write_text("export const ready = true;\n", encoding="utf-8")

    report = build_project_health_report(tmp_path)

    assert report.source_files == 2
    assert report.python_files == 1
    assert report.functions == 2
    assert report.todo_markers == 1
    assert report.duplicate_groups == 1
    assert any(item.category == "duplication" for item in report.findings)
    assert any(item.category == "work-items" for item in report.findings)


def test_report_is_json_compatible_and_deterministic(tmp_path: Path) -> None:
    (tmp_path / "clean.py").write_text("def ready():\n    return True\n", encoding="utf-8")

    first = project_health_to_dict(build_project_health_report(tmp_path))
    second = project_health_to_dict(build_project_health_report(tmp_path))

    assert first == second
    assert first["root"] == str(tmp_path.resolve())
    assert json.loads(json.dumps(first))["functions"] == 1


def test_empty_project_has_no_findings(tmp_path: Path) -> None:
    report = build_project_health_report(tmp_path)

    assert report.source_files == 0
    assert report.python_files == 0
    assert report.findings == ()


def test_health_forwards_aggregate_scan_budget(tmp_path: Path) -> None:
    source = "def ready():\n    return True\n"
    first_file = tmp_path / "a.py"
    first_file.write_text(source, encoding="utf-8")
    (tmp_path / "b.py").write_text(source, encoding="utf-8")

    # Use the on-disk size because Windows text mode translates newlines.
    report = build_project_health_report(
        tmp_path, max_total_bytes=first_file.stat().st_size
    )

    assert report.source_files == 1
    assert report.python_files == 1
    assert report.files_skipped == 1


def test_health_includes_python_pattern_findings(tmp_path: Path) -> None:
    (tmp_path / "service.py").write_text(
        "def collect(items=[]):\n    return items\n", encoding="utf-8"
    )

    report = build_project_health_report(tmp_path)

    assert report.pattern_findings == 1
    assert any(item.category == "python-patterns" for item in report.findings)


def test_sarif_export_preserves_rule_and_location(tmp_path: Path) -> None:
    (tmp_path / "service.py").write_text(
        "def collect(items=[]):\n    return items\n", encoding="utf-8"
    )

    report = build_project_health_report(tmp_path)
    sarif = project_health_to_sarif(report)

    assert sarif["version"] == "2.1.0"
    run = sarif["runs"][0]
    result = run["results"][0]
    assert result["ruleId"] == "OMNORA/python-patterns"
    assert result["locations"][0]["physicalLocation"]["region"]["startLine"] == 1


def test_health_includes_maintainability_and_coverage_findings(tmp_path) -> None:
    (tmp_path / "wide.py").write_text(
        "def wide(a, b, c, d, e, f):\n    return a\n", encoding="utf-8"
    )
    (tmp_path / "broken.py").write_text("def broken(:\n", encoding="utf-8")

    report = build_project_health_report(tmp_path)
    categories = {item.category for item in report.findings}

    assert "maintainability" in categories
    assert "analysis-coverage" in categories
    coverage = next(item for item in report.findings if item.category == "analysis-coverage")
    assert coverage.severity == "incomplete"
