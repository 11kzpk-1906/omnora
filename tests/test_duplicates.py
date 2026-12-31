"""Tests for normalized Python duplicate-code candidate detection."""

from pathlib import Path

import pytest

from omnora.intelligence.duplicates import find_duplicate_python_code


def test_finds_structurally_similar_functions_across_files(tmp_path: Path) -> None:
    first = (
        "def calculate_total(items):\n"
        "    result = 0\n"
        "    for item in items:\n"
        "        result += item.value\n"
        "    if result > 100:\n"
        "        result = result * 0.9\n"
        "    return result\n"
    )
    second = (
        "def compute_amount(products):\n"
        "    amount = 5\n"
        "    for product in products:\n"
        "        amount += product.value\n"
        "    if amount > 200:\n"
        "        amount = amount * 0.8\n"
        "    return amount\n"
    )
    (tmp_path / "one.py").write_text(first, encoding="utf-8")
    (tmp_path / "two.py").write_text(second, encoding="utf-8")

    report = find_duplicate_python_code(tmp_path)
    assert report.files_analyzed == 2
    assert report.functions_considered == 2
    assert len(report.groups) == 1
    assert {item.path for item in report.groups[0].locations} == {
        Path("one.py"), Path("two.py")
    }


def test_ignores_small_functions_and_skips_invalid_python(tmp_path: Path) -> None:
    (tmp_path / "small.py").write_text("def tiny():\n    return 1\n", encoding="utf-8")
    (tmp_path / "broken.py").write_text("def broken(:\n", encoding="utf-8")
    report = find_duplicate_python_code(tmp_path)
    assert report.groups == ()
    assert report.syntax_errors == 1
    assert report.files_skipped == 1


def test_respects_file_and_group_limits(tmp_path: Path) -> None:
    body = (
        "def first(value):\n"
        "    result = value + 1\n"
        "    result = result * 2\n"
        "    result = result - 3\n"
        "    result = result / 4\n"
        "    return result\n"
    )
    (tmp_path / "a.py").write_text(body, encoding="utf-8")
    (tmp_path / "b.py").write_text(body.replace("first", "second"), encoding="utf-8")
    (tmp_path / "c.py").write_text(body.replace("first", "third"), encoding="utf-8")
    report = find_duplicate_python_code(tmp_path, max_files=2, min_ast_nodes=1, max_groups=1)
    assert report.files_analyzed == 2
    assert report.files_skipped == 1
    assert len(report.groups) <= 1


def test_respects_aggregate_byte_budget(tmp_path: Path) -> None:
    body = "def calculate(value):\n    return value + 1\n"
    first_file = tmp_path / "a.py"
    first_file.write_text(body, encoding="utf-8")
    (tmp_path / "b.py").write_text(body, encoding="utf-8")

    # Use the on-disk size because Windows text mode translates newlines.
    report = find_duplicate_python_code(
        tmp_path, max_total_bytes=first_file.stat().st_size
    )

    assert report.files_analyzed == 1
    assert report.files_skipped == 1
    assert report.functions_considered == 1


def test_rejects_invalid_path_and_limits(tmp_path: Path) -> None:
    with pytest.raises(FileNotFoundError):
        find_duplicate_python_code(tmp_path / "missing")
    with pytest.raises(ValueError, match="positive"):
        find_duplicate_python_code(tmp_path, max_groups=0)
    with pytest.raises(ValueError, match="positive"):
        find_duplicate_python_code(tmp_path, max_total_bytes=0)
    file_path = tmp_path / "module.py"
    file_path.write_text("x = 1\n", encoding="utf-8")
    with pytest.raises(NotADirectoryError):
        find_duplicate_python_code(file_path)


def test_annotations_and_docstrings_are_normalized(tmp_path: Path) -> None:
    template = (
        "def calculate_{name}(items: list) -> int:\n"
        "    \"\"\"{docstring}\"\"\"\n"
        "    result = 0\n"
        "    for item in items:\n"
        "        result += item.value\n"
        "    if result > 100:\n"
        "        result = result * 0.9\n"
        "    def helper(value: int) -> int:\n"
        "        return value + result\n"
        "    return helper(result)\n"
    )
    (tmp_path / "one.py").write_text(
        template.format(name="alpha", docstring="First summary"), encoding="utf-8"
    )
    (tmp_path / "two.py").write_text(
        template.format(name="beta", docstring="Completely different words"),
        encoding="utf-8",
    )

    report = find_duplicate_python_code(tmp_path)
    # Outer functions and their inner helpers are all considered.
    assert report.functions_considered == 4
    assert any(
        {item.function for item in group.locations}
        == {"calculate_alpha", "calculate_beta"}
        for group in report.groups
    )


def test_duplicate_skips_oversized_and_undecodable_files(tmp_path: Path) -> None:
    (tmp_path / "a.py").write_text("def a():\n    return 1\n", encoding="utf-8")
    oversized = find_duplicate_python_code(tmp_path, max_file_bytes=1)
    assert oversized.files_analyzed == 0
    assert oversized.files_skipped == 1

    binary_dir = tmp_path / "binary"
    binary_dir.mkdir()
    (binary_dir / "bad.py").write_bytes(b"\xff\xfe")
    undecodable = find_duplicate_python_code(binary_dir)
    assert undecodable.files_analyzed == 0
    assert undecodable.files_skipped == 1
