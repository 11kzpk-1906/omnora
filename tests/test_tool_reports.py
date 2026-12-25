"""Tests for local Ruff and coverage report ingestion."""

import json
from pathlib import Path

import pytest

from omnora.intelligence.tool_reports import (
    coverage_report_to_dict,
    parse_coverage_xml_report,
    parse_ruff_json_report,
    ruff_report_to_dict,
)


def test_parses_ruff_json_diagnostics(tmp_path: Path) -> None:
    report_path = tmp_path / "ruff.json"
    report_path.write_text(
        json.dumps(
            [
                {
                    "code": "F401",
                    "message": "Unused import",
                    "filename": "src/app.py",
                    "location": {"row": 8, "column": 1},
                },
                {
                    "code": "E501",
                    "message": "Line too long",
                    "filename": "src/app.py",
                    "location": {"row": 3, "column": 101},
                },
            ]
        ),
        encoding="utf-8",
    )

    report = parse_ruff_json_report(report_path)

    assert report.diagnostics == 2
    assert report.files_affected == 1
    assert report.findings[0].code == "E501"
    assert report.findings[0].line == 3
    assert ruff_report_to_dict(report)["path"] == str(report_path.resolve())


def test_rejects_invalid_ruff_reports_and_limits(tmp_path: Path) -> None:
    invalid = tmp_path / "invalid.json"
    invalid.write_text('{"not": "a list"}', encoding="utf-8")
    with pytest.raises(ValueError, match="list of diagnostics"):
        parse_ruff_json_report(invalid)

    oversized = tmp_path / "oversized.json"
    oversized.write_text("[]", encoding="utf-8")
    with pytest.raises(ValueError, match="size limit"):
        parse_ruff_json_report(oversized, max_bytes=1)


def test_parses_coverage_xml_totals(tmp_path: Path) -> None:
    report_path = tmp_path / "coverage.xml"
    report_path.write_text(
        '<coverage lines-covered="75" lines-valid="100" '
        'branches-covered="12" branches-valid="20" />',
        encoding="utf-8",
    )

    report = parse_coverage_xml_report(report_path)

    assert report.line_percent == 75.0
    assert report.branch_percent == 60.0
    assert coverage_report_to_dict(report)["lines_valid"] == 100


def test_coverage_without_branch_data_and_rejects_entities(tmp_path: Path) -> None:
    no_branches = tmp_path / "no-branches.xml"
    no_branches.write_text(
        '<coverage lines-covered="0" lines-valid="0" />',
        encoding="utf-8",
    )
    assert parse_coverage_xml_report(no_branches).branch_percent is None

    unsafe = tmp_path / "unsafe.xml"
    unsafe.write_text(
        '<!DOCTYPE coverage [<!ENTITY x "value">]><coverage />',
        encoding="utf-8",
    )
    with pytest.raises(ValueError, match="DTD and entity"):
        parse_coverage_xml_report(unsafe)
