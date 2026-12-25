"""Tests for conservative Python bug-prone pattern checks."""

from pathlib import Path

from omnora.intelligence.patterns import analyze_python_patterns


def test_detects_common_review_patterns_and_skips_test_asserts(tmp_path: Path) -> None:
    (tmp_path / "service.py").write_text(
        "def collect(items=[]):\n"
        "    return items\n\n"
        "def risky(value):\n"
        "    try:\n"
        "        result = eval(value)\n"
        "    except:\n"
        "        pass\n"
        "    return result\n\n"
        "def broad():\n"
        "    try:\n"
        "        return 1\n"
        "    except Exception:\n"
        "        pass\n\n"
        "def check(value):\n"
        "    assert value\n",
        encoding="utf-8",
    )
    tests = tmp_path / "tests"
    tests.mkdir()
    (tests / "test_service.py").write_text(
        "def test_value():\n    assert True\n", encoding="utf-8"
    )

    report = analyze_python_patterns(tmp_path)
    rules = [item.rule_id for item in report.findings]

    assert rules.count("PY001") == 1
    assert rules.count("PY002") == 2
    assert rules.count("PY003") == 2
    assert rules.count("PY004") == 1
    assert rules.count("PY005") == 1
    assert all(item.path.as_posix() == "service.py" for item in report.findings)


def test_reports_syntax_errors_and_findings_truncation(tmp_path: Path) -> None:
    (tmp_path / "a.py").write_text(
        "def collect(items=[]):\n    return items\n"
        "try:\n    pass\nexcept:\n    pass\n",
        encoding="utf-8",
    )
    (tmp_path / "broken.py").write_text("def invalid(:\n", encoding="utf-8")

    report = analyze_python_patterns(tmp_path, max_findings=1)

    assert len(report.findings) == 1
    assert report.findings_truncated is True
    assert report.syntax_errors == 1
    assert report.files_skipped == 1


def test_pattern_analysis_validates_limits(tmp_path: Path) -> None:
    try:
        analyze_python_patterns(tmp_path, max_total_bytes=0)
    except ValueError as exc:
        assert "positive integers" in str(exc)
    else:
        raise AssertionError("Expected a ValueError for an invalid analysis limit.")
