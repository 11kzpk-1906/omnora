"""Tests for the static Python dependency graph."""

from pathlib import Path

import pytest

from omnora.intelligence.dependencies import analyze_python_imports


def test_finds_local_import_edges_and_cycles(tmp_path: Path) -> None:
    (tmp_path / "alpha.py").write_text(
        "import beta\n\ndef alpha():\n    return beta.value\n", encoding="utf-8"
    )
    (tmp_path / "beta.py").write_text(
        "from alpha import alpha\nvalue = alpha\n", encoding="utf-8"
    )
    (tmp_path / "gamma.py").write_text("value = 3\n", encoding="utf-8")

    report = analyze_python_imports(tmp_path)

    assert report.modules_analyzed == 3
    assert report.edges == 2
    assert report.cycles[0].modules == ("alpha", "beta")
    modules = {item.name: item for item in report.modules}
    assert modules["alpha"].dependencies == ("beta",)
    assert modules["beta"].dependents == ("alpha",)
    assert modules["gamma"].dependencies == ()


def test_resolves_package_and_relative_imports(tmp_path: Path) -> None:
    package = tmp_path / "samplepkg"
    package.mkdir()
    (package / "__init__.py").write_text("", encoding="utf-8")
    (package / "service.py").write_text(
        "from . import helpers\n", encoding="utf-8"
    )
    (package / "helpers.py").write_text("VALUE = 7\n", encoding="utf-8")

    report = analyze_python_imports(tmp_path)
    modules = {item.name: item for item in report.modules}

    assert "samplepkg.service" in modules
    assert "samplepkg.helpers" in modules["samplepkg.service"].dependencies


def test_reports_syntax_errors_and_file_limits(tmp_path: Path) -> None:
    (tmp_path / "a.py").write_text("def broken(:\n", encoding="utf-8")
    (tmp_path / "b.py").write_text("value = 1\n", encoding="utf-8")

    report = analyze_python_imports(tmp_path, max_files=1)

    assert report.syntax_errors == 1
    assert report.files_skipped == 2
    assert report.modules_analyzed == 0


def test_detects_self_import_cycle(tmp_path: Path) -> None:
    (tmp_path / "self_ref.py").write_text(
        "import self_ref\nVALUE = 1\n", encoding="utf-8"
    )

    report = analyze_python_imports(tmp_path)

    assert len(report.cycles) == 1
    assert report.cycles[0].modules == ("self_ref",)


def test_resolves_relative_imports_and_beyond_top_level(tmp_path: Path) -> None:
    package = tmp_path / "pkg"
    package.mkdir()
    (package / "__init__.py").write_text("", encoding="utf-8")
    (package / "sibling.py").write_text("value = 1\n", encoding="utf-8")
    (package / "sub.py").write_text(
        "from . import sibling\nfrom .sibling import value\nfrom .. import outside\n",
        encoding="utf-8",
    )
    (tmp_path / "top.py").write_text("from .. import sibling\n", encoding="utf-8")

    report = analyze_python_imports(tmp_path)
    sub = next(item for item in report.modules if item.name == "pkg.sub")
    assert set(sub.dependencies) == {"pkg", "pkg.sibling"}
    assert report.external_imports >= 2


def test_diamond_imports_have_no_cycles(tmp_path: Path) -> None:
    (tmp_path / "a.py").write_text("import b\nimport d\n", encoding="utf-8")
    (tmp_path / "b.py").write_text("import d\n", encoding="utf-8")
    (tmp_path / "d.py").write_text("value = 1\n", encoding="utf-8")

    report = analyze_python_imports(tmp_path)
    assert report.edges == 3
    assert report.cycles == ()


def test_dependency_limits_and_duplicate_module_names(tmp_path: Path) -> None:
    (tmp_path / "notes.txt").write_text("not python\n", encoding="utf-8")
    with pytest.raises(FileNotFoundError):
        analyze_python_imports(tmp_path / "missing")
    file_path = tmp_path / "module.py"
    file_path.write_text("import os\n", encoding="utf-8")
    with pytest.raises(NotADirectoryError):
        analyze_python_imports(file_path)
    with pytest.raises(ValueError, match="positive"):
        analyze_python_imports(tmp_path, max_files=0)

    (tmp_path / "other.py").write_text("import os\n", encoding="utf-8")
    limited = analyze_python_imports(tmp_path, max_files=1)
    assert limited.modules_analyzed == 1
    assert limited.files_skipped >= 1

    oversized = analyze_python_imports(tmp_path, max_total_bytes=1)
    assert oversized.modules_analyzed == 0

    per_file_limited = analyze_python_imports(tmp_path, max_file_bytes=1)
    assert per_file_limited.modules_analyzed == 0
    assert per_file_limited.files_skipped >= 1

    binary_dir = tmp_path / "binary"
    binary_dir.mkdir()
    (binary_dir / "bad.py").write_bytes(b"\xff\xfe")
    assert analyze_python_imports(binary_dir).files_skipped == 1

    duplicate_dir = tmp_path / "dup"
    (duplicate_dir / "a").mkdir(parents=True)
    (duplicate_dir / "a.py").write_text("value = 1\n", encoding="utf-8")
    (duplicate_dir / "a" / "__init__.py").write_text("", encoding="utf-8")
    duplicate = analyze_python_imports(duplicate_dir)
    assert duplicate.modules_analyzed == 1
    assert duplicate.files_skipped == 1
