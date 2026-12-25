"""Tests for static Python test discovery."""

from pathlib import Path

import pytest

from omnora.intelligence.test_discovery import discover_python_tests


def test_discovers_pytest_functions_and_classes(tmp_path: Path) -> None:
    (tmp_path / "test_billing.py").write_text(
        "import pytest\n\ndef test_total():\n    assert 1 == 1\n"
        "\nclass TestInvoice:\n    def test_due_date(self):\n        pass\n",
        encoding="utf-8",
    )
    (tmp_path / "helper.py").write_text(
        "def test_helper():\n    pass\n", encoding="utf-8"
    )

    report = discover_python_tests(tmp_path)

    assert report.test_files == 2
    assert report.test_cases == 3
    assert report.test_classes == 1
    assert report.pytest_files == 1
    assert report.files[0].path == Path("helper.py")


def test_reports_unittest_and_syntax_errors(tmp_path: Path) -> None:
    (tmp_path / "test_case.py").write_text(
        "import unittest\nclass TestCase(unittest.TestCase):\n"
        "    def test_valid(self):\n        self.assertTrue(True)\n",
        encoding="utf-8",
    )
    (tmp_path / "test_broken.py").write_text("def test_bad(:\n", encoding="utf-8")

    report = discover_python_tests(tmp_path)

    assert report.test_files == 1
    assert report.test_cases == 1
    assert report.unittest_files == 1
    assert report.syntax_errors == 1
    assert report.files_skipped == 1


def test_ignores_generated_directories_and_respects_limits(tmp_path: Path) -> None:
    (tmp_path / ".venv").mkdir()
    (tmp_path / ".venv" / "test_hidden.py").write_text(
        "def test_hidden(): pass\n", encoding="utf-8"
    )
    (tmp_path / "test_visible.py").write_text(
        "def test_visible(): pass\n", encoding="utf-8"
    )

    report = discover_python_tests(tmp_path, max_files=1)

    assert report.test_files == 1
    assert report.test_cases == 1
    assert report.files_scanned == 1


def test_rejects_invalid_limits(tmp_path: Path) -> None:
    with pytest.raises(ValueError):
        discover_python_tests(tmp_path, max_files=0)
