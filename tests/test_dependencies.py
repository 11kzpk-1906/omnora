"""Tests for the static Python dependency graph."""

from pathlib import Path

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
