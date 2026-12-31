"""Tests for preview-only workflow plan generation."""

import json
from pathlib import Path

import pytest

from omnora.intelligence.workflow import build_workflow_plan, workflow_plan_to_dict


def test_builds_python_plan_from_project_metadata(tmp_path: Path) -> None:
    (tmp_path / "pyproject.toml").write_text(
        "[build-system]\nrequires = ['hatchling']\n"
        "[project]\n"
        "dependencies = ['ruff>=0.6']\n"
        "[project.optional-dependencies]\n"
        "dev = ['pytest>=8', 'mypy>=1']\n"
        "[tool.ruff]\nline-length = 100\n"
        "[tool.mypy]\nstrict = true\n",
        encoding="utf-8",
    )
    (tmp_path / "tests").mkdir()

    report = build_workflow_plan(tmp_path)
    commands = [item.command for item in report.steps]

    assert report.project_types == ("Python",)
    assert "python -m pytest" in commands
    assert "ruff check ." in commands
    assert "mypy src" in commands
    assert "python -m build" in commands
    assert any("does not execute shell commands" in note for note in report.notes)


def test_builds_node_plan_using_detected_package_manager(tmp_path: Path) -> None:
    (tmp_path / "package.json").write_text(
        json.dumps(
            {
                "scripts": {
                    "test": "echo tests",
                    "lint": "echo lint",
                    "build": "echo build",
                }
            }
        ),
        encoding="utf-8",
    )
    (tmp_path / "pnpm-lock.yaml").write_text("lockfileVersion: '9.0'\n", encoding="utf-8")

    report = build_workflow_plan(tmp_path)

    assert report.project_types == ("Node.js",)
    assert {item.command for item in report.steps} == {
        "pnpm run test",
        "pnpm run lint",
        "pnpm run build",
    }


def test_detects_rust_go_and_maven_manifests(tmp_path: Path) -> None:
    for filename in ("Cargo.toml", "go.mod", "pom.xml"):
        (tmp_path / filename).write_text("", encoding="utf-8")

    report = build_workflow_plan(tmp_path)
    commands = {item.command for item in report.steps}

    assert report.project_types == ("Go", "Maven", "Rust")
    assert {"cargo test", "go test ./...", "mvn test"} <= commands


def test_reports_invalid_manifests_and_empty_projects(tmp_path: Path) -> None:
    (tmp_path / "package.json").write_text("{invalid", encoding="utf-8")

    report = build_workflow_plan(tmp_path)

    assert report.project_types == ()
    assert report.steps == ()
    assert any("could not be parsed" in note for note in report.notes)
    assert workflow_plan_to_dict(report)["root"] == str(tmp_path.resolve())


def test_workflow_validates_paths(tmp_path: Path) -> None:
    with pytest.raises(FileNotFoundError):
        build_workflow_plan(tmp_path / "missing")
    file_path = tmp_path / "pyproject.toml"
    file_path.write_text("[project]\nname = 'x'\n", encoding="utf-8")
    with pytest.raises(NotADirectoryError):
        build_workflow_plan(file_path)


def test_workflow_ignores_oversized_and_non_object_manifests(tmp_path: Path) -> None:
    (tmp_path / "pyproject.toml").write_text(
        "# " + "x" * 1_000_001, encoding="utf-8"
    )
    (tmp_path / "package.json").write_text("[1, 2]", encoding="utf-8")

    report = build_workflow_plan(tmp_path)

    assert any("exceeds the manifest size limit" in note for note in report.notes)
    assert any("did not contain an object" in note for note in report.notes)


def test_workflow_tolerates_non_table_project_metadata(tmp_path: Path) -> None:
    (tmp_path / "pyproject.toml").write_text("project = 1\ntool = 1\n", encoding="utf-8")

    report = build_workflow_plan(tmp_path)

    assert report.project_types == ("Python",)
    assert report.steps == ()
def test_workflow_manifest_read_is_bounded_when_file_grows(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    manifest = tmp_path / "pyproject.toml"
    manifest.write_text("[project]\\nname = 'sample'\\n", encoding="utf-8")
    original_open = Path.open

    def open_and_grow(
        path: Path, mode: str = "r", *args: object, **kwargs: object
    ):
        stream = original_open(path, mode, *args, **kwargs)
        if path == manifest and mode == "rb":
            manifest.write_bytes(b"#" + b"x" * 1_000_001)
        return stream

    monkeypatch.setattr(Path, "open", open_and_grow)

    report = build_workflow_plan(tmp_path)

    assert report.project_types == ()
    assert any("exceeds the manifest size limit" in note for note in report.notes)

