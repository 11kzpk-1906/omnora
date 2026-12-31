"""Tests for conservative Python bug-prone pattern checks."""

import json
from pathlib import Path

from omnora.intelligence.patterns import analyze_python_patterns, pattern_report_to_dict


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


def test_pattern_report_is_json_compatible(tmp_path: Path) -> None:
    (tmp_path / "service.py").write_text(
        "def collect(items=[]):\n    return items\n", encoding="utf-8"
    )

    report = analyze_python_patterns(tmp_path)
    payload = pattern_report_to_dict(report)

    assert json.loads(json.dumps(payload))["findings"][0]["rule_id"] == "PY001"
    assert payload["findings"][0]["path"] == "service.py"


def test_detects_tuple_async_and_keyword_mutable_defaults(tmp_path: Path) -> None:
    (tmp_path / "defaults.py").write_text(
        "def pair(value=([], 1)):\n    return value\n\n"
        "async def fetch(cache=list()):\n    return cache\n\n"
        "def options(*, settings=dict()):\n    return settings\n",
        encoding="utf-8",
    )

    report = analyze_python_patterns(tmp_path)

    messages = [item.message for item in report.findings if item.rule_id == "PY001"]
    assert len(messages) == 3
    assert any("Async function 'fetch'" in message for message in messages)


def test_exception_name_forms_and_attribute_eval(tmp_path: Path) -> None:
    (tmp_path / "names.py").write_text(
        "import builtins\nimport helpers\n\n"
        "def run(value):\n"
        "    try:\n        helpers.eval(value)\n"
        "    except builtins.Exception:\n        raise\n"
        "    try:\n        return 1\n"
        "    except (ValueError, Exception):\n        raise\n"
        "    try:\n        return 2\n"
        "    except helpers.errors[0]:\n        raise\n",
        encoding="utf-8",
    )

    report = analyze_python_patterns(tmp_path)
    rules = [item.rule_id for item in report.findings]

    assert rules.count("PY002") == 2
    assert rules.count("PY004") == 1


def test_pattern_skips_oversized_undecodable_and_excess_files(tmp_path: Path) -> None:
    (tmp_path / "a.py").write_text("x = eval('1')\n", encoding="utf-8")
    (tmp_path / "b.py").write_text("y = eval('2')\n", encoding="utf-8")
    (tmp_path / "binary.py").write_bytes(b"\xff\xfe not utf-8")

    limited = analyze_python_patterns(tmp_path, max_files=1)
    assert limited.files_analyzed == 1
    assert limited.files_skipped >= 1

    oversized = analyze_python_patterns(tmp_path, max_file_bytes=1)
    assert oversized.files_analyzed == 0
    assert oversized.files_skipped == 3

    total_limited = analyze_python_patterns(tmp_path, max_total_bytes=5)
    assert total_limited.files_analyzed == 0
    assert total_limited.files_skipped == 3

    binary_dir = tmp_path / "binary-only"
    binary_dir.mkdir()
    (binary_dir / "binary.py").write_bytes(b"\xff\xfe not utf-8")
    undecodable = analyze_python_patterns(binary_dir)
    assert undecodable.files_analyzed == 0
    assert undecodable.files_skipped == 1


def test_pattern_analysis_rejects_missing_and_file_paths(tmp_path: Path) -> None:
    missing = tmp_path / "missing"
    try:
        analyze_python_patterns(missing)
    except FileNotFoundError as exc:
        assert "does not exist" in str(exc)
    else:
        raise AssertionError("Expected FileNotFoundError for a missing path.")

    file_path = tmp_path / "module.py"
    file_path.write_text("x = 1\n", encoding="utf-8")
    try:
        analyze_python_patterns(file_path)
    except NotADirectoryError as exc:
        assert "not a directory" in str(exc)
    else:
        raise AssertionError("Expected NotADirectoryError for a file path.")
