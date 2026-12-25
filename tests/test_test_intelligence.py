"""Tests for static test discovery and JUnit report ingestion."""

import json
from pathlib import Path

import pytest

from omnora.intelligence.test_discovery import discover_python_tests
from omnora.intelligence.test_results import (
    parse_junit_report,
    result_report_to_dict,
    result_report_to_json,
)


def test_discovers_pytest_and_unittest_conventions(tmp_path: Path) -> None:
    tests_dir = tmp_path / "tests"
    tests_dir.mkdir()
    (tests_dir / "test_math.py").write_text(
        "def test_add():\n    assert 1 + 1 == 2\n\n"
        "class TestMath:\n"
        "    def test_subtract(self):\n        assert 2 - 1 == 1\n",
        encoding="utf-8",
    )
    (tmp_path / "helpers.py").write_text(
        "def test_helper_name():\n    return True\n", encoding="utf-8"
    )
    (tmp_path / "math_test.py").write_text(
        "async def test_async_value():\n    return 3\n", encoding="utf-8"
    )

    report = discover_python_tests(tmp_path)

    assert report.files_examined == 3
    assert report.test_files == 2
    assert report.test_functions == 3
    assert report.test_classes == 1
    assert [item.path.as_posix() for item in report.files] == [
        "math_test.py",
        "tests/test_math.py",
    ]


def test_discovery_reports_syntax_errors_and_limits(tmp_path: Path) -> None:
    (tmp_path / "test_bad.py").write_text("def test_broken(:\n", encoding="utf-8")
    (tmp_path / "test_good.py").write_text("def test_ok():\n    pass\n", encoding="utf-8")

    report = discover_python_tests(tmp_path, max_files=1)

    assert report.files_examined == 1
    assert report.syntax_errors == 1
    assert report.files_skipped == 2
    assert report.test_files == 0


def test_parses_junit_report_counts_and_duration(tmp_path: Path) -> None:
    report_path = tmp_path / "junit.xml"
    report_path.write_text(
        """<?xml version="1.0"?>
        <testsuites>
          <testsuite name="unit" tests="4">
            <testcase classname="sample" name="ok" time="0.25" />
            <testcase classname="sample" name="bad" time="1.0">
              <failure message="assertion failed" />
            </testcase>
            <testcase classname="sample" name="broken" time="0.5">
              <error message="exception" />
            </testcase>
            <testcase classname="sample" name="later" time="0.1">
              <skipped />
            </testcase>
          </testsuite>
        </testsuites>""",
        encoding="utf-8",
    )

    report = parse_junit_report(report_path)

    assert report.test_cases == 4
    assert report.passed == 1
    assert report.failures == 1
    assert report.errors == 1
    assert report.skipped == 1
    assert report.duration_seconds == 1.85
    assert json.loads(result_report_to_json(report))["passed"] == 1
    assert result_report_to_dict(report)["path"] == str(report_path.resolve())


def test_rejects_invalid_root_and_entity_declarations(tmp_path: Path) -> None:
    wrong_root = tmp_path / "wrong.xml"
    wrong_root.write_text("<root />", encoding="utf-8")
    with pytest.raises(ValueError, match="Expected a JUnit"):
        parse_junit_report(wrong_root)

    unsafe = tmp_path / "unsafe.xml"
    unsafe.write_text(
        '<!DOCTYPE testsuite [<!ENTITY x "value">]><testsuite />',
        encoding="utf-8",
    )
    with pytest.raises(ValueError, match="DTD and entity"):
        parse_junit_report(unsafe)


def test_rejects_oversized_and_malformed_reports(tmp_path: Path) -> None:
    oversized = tmp_path / "large.xml"
    oversized.write_text("<testsuite />", encoding="utf-8")
    with pytest.raises(ValueError, match="size limit"):
        parse_junit_report(oversized, max_bytes=2)

    malformed = tmp_path / "malformed.xml"
    malformed.write_text("<testsuite>", encoding="utf-8")
    with pytest.raises(ValueError, match="Invalid JUnit"):
        parse_junit_report(malformed)
