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

    unsafe_utf16 = tmp_path / "unsafe-utf16.xml"
    unsafe_utf16.write_bytes(
        '<!DOCTYPE coverage [<!ENTITY x "value">]><coverage />'.encode("utf-16")
    )
    with pytest.raises(ValueError, match="DTD and entity"):
        parse_coverage_xml_report(unsafe_utf16)


def test_report_path_and_limit_validation(tmp_path: Path) -> None:
    with pytest.raises(FileNotFoundError, match="does not exist"):
        parse_ruff_json_report(tmp_path / "missing.json")

    with pytest.raises(ValueError, match="not a file"):
        parse_ruff_json_report(tmp_path)

    report_path = tmp_path / "ruff.json"
    report_path.write_text("[]", encoding="utf-8")
    with pytest.raises(ValueError, match="must be positive"):
        parse_ruff_json_report(report_path, max_bytes=0)
    with pytest.raises(ValueError, match="must be positive"):
        parse_ruff_json_report(report_path, max_diagnostics=0)


def test_rejects_malformed_ruff_payloads(tmp_path: Path) -> None:
    invalid_json = tmp_path / "invalid.json"
    invalid_json.write_text("not json", encoding="utf-8")
    with pytest.raises(ValueError, match="Invalid Ruff JSON"):
        parse_ruff_json_report(invalid_json)

    non_dict = tmp_path / "non-dict.json"
    non_dict.write_text(json.dumps([1]), encoding="utf-8")
    with pytest.raises(ValueError, match="JSON objects"):
        parse_ruff_json_report(non_dict)

    too_many = tmp_path / "many.json"
    entry = {
        "code": "F401",
        "message": "x",
        "filename": "a.py",
        "location": {"row": 1, "column": 1},
    }
    too_many.write_text(json.dumps([entry, entry]), encoding="utf-8")
    with pytest.raises(ValueError, match="diagnostic limit"):
        parse_ruff_json_report(too_many, max_diagnostics=1)


def test_ruff_diagnostic_defaults_for_missing_or_bad_fields(tmp_path: Path) -> None:
    report_path = tmp_path / "ruff.json"
    report_path.write_text(
        json.dumps(
            [
                {"location": "not-an-object"},
                {"code": "E501", "location": {"row": "bad", "column": None}},
            ]
        ),
        encoding="utf-8",
    )

    report = parse_ruff_json_report(report_path)

    assert report.diagnostics == 2
    first = next(item for item in report.findings if item.code == "UNKNOWN")
    assert first.message == "No message supplied."
    assert (first.line, first.column) == (1, 1)
    bad_row = next(item for item in report.findings if item.code == "E501")
    assert (bad_row.line, bad_row.column) == (1, 1)


def test_rejects_malformed_coverage_reports(tmp_path: Path) -> None:
    invalid_xml = tmp_path / "invalid.xml"
    invalid_xml.write_text("<coverage", encoding="utf-8")
    with pytest.raises(ValueError, match="Invalid coverage XML"):
        parse_coverage_xml_report(invalid_xml)

    wrong_root = tmp_path / "wrong.xml"
    wrong_root.write_text("<report />", encoding="utf-8")
    with pytest.raises(ValueError, match="Cobertura-style"):
        parse_coverage_xml_report(wrong_root)

    bad_count = tmp_path / "bad-count.xml"
    bad_count.write_text(
        '<coverage lines-covered="abc" lines-valid="10" />', encoding="utf-8"
    )
    with pytest.raises(ValueError, match="invalid 'lines-covered'"):
        parse_coverage_xml_report(bad_count)

    negative = tmp_path / "negative.xml"
    negative.write_text(
        '<coverage lines-covered="-5" lines-valid="10" />', encoding="utf-8"
    )
    report = parse_coverage_xml_report(negative)
    assert report.lines_covered == 0
    assert report.line_percent == 0.0
def test_ruff_report_read_is_bounded_when_file_grows(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    report_path = tmp_path / "ruff.json"
    report_path.write_text("[]", encoding="utf-8")
    original_open = Path.open

    def open_and_grow(
        path: Path, mode: str = "r", *args: object, **kwargs: object
    ):
        stream = original_open(path, mode, *args, **kwargs)
        if path == report_path and mode == "rb":
            report_path.write_bytes(b" " * 64)
        return stream

    monkeypatch.setattr(Path, "open", open_and_grow)

    with pytest.raises(ValueError, match="size limit"):
        parse_ruff_json_report(report_path, max_bytes=16)

