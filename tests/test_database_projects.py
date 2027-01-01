"""Tests for persistent local project registration."""

from pathlib import Path

import pytest

from omnora.core.database import Database


def test_register_and_list_projects(tmp_path: Path) -> None:
    database = Database(tmp_path / "omnora.db")
    database.initialize()
    project = tmp_path / "sample-project"
    project.mkdir()

    registered = database.register_project(project)

    assert registered.name == "sample-project"
    assert registered.project_path == str(project.resolve())
    assert registered.project_id > 0
    assert database.list_registered_projects() == (registered,)


def test_register_project_with_custom_name(tmp_path: Path) -> None:
    database = Database(tmp_path / "omnora.db")
    database.initialize()
    project = tmp_path / "sample-project"
    project.mkdir()

    registered = database.register_project(project, name="  My Project  ")

    assert registered.name == "My Project"


def test_duplicate_project_registration_is_rejected(tmp_path: Path) -> None:
    database = Database(tmp_path / "omnora.db")
    database.initialize()
    project = tmp_path / "sample-project"
    project.mkdir()
    database.register_project(project)

    with pytest.raises(ValueError, match="already registered"):
        database.register_project(project)


def test_registration_requires_existing_directory(tmp_path: Path) -> None:
    database = Database(tmp_path / "omnora.db")
    database.initialize()

    with pytest.raises(ValueError, match="directory"):
        database.register_project(tmp_path / "missing")


def test_registration_rejects_parent_directory_segments(tmp_path: Path) -> None:
    database = Database(tmp_path / "omnora.db")
    database.initialize()

    with pytest.raises(ValueError, match="parent-directory"):
        database.register_project(tmp_path / "sample-project" / "..")


def test_registration_rejects_file_paths(tmp_path: Path) -> None:
    database = Database(tmp_path / "omnora.db")
    database.initialize()
    project_file = tmp_path / "project.txt"
    project_file.write_text("example", encoding="utf-8")

    with pytest.raises(ValueError, match="directory"):
        database.register_project(project_file)


def test_registration_rejects_blank_names(tmp_path: Path) -> None:
    database = Database(tmp_path / "omnora.db")
    database.initialize()
    project = tmp_path / "sample-project"
    project.mkdir()

    with pytest.raises(ValueError, match="name"):
        database.register_project(project, name="   ")


def test_remove_project_only_removes_registration(tmp_path: Path) -> None:
    database = Database(tmp_path / "omnora.db")
    database.initialize()
    project = tmp_path / "sample-project"
    project.mkdir()
    source = project / "main.py"
    source.write_text("print('hello')", encoding="utf-8")
    registered = database.register_project(project)

    assert database.remove_registered_project(registered.project_id) is True
    assert database.list_registered_projects() == ()
    assert source.exists()
    assert database.remove_registered_project(registered.project_id) is False


def test_project_registration_requires_initialization(tmp_path: Path) -> None:
    database = Database(tmp_path / "omnora.db")
    project = tmp_path / "sample-project"
    project.mkdir()

    with pytest.raises(RuntimeError, match="omnora init"):
        database.register_project(project)


def test_project_registration_preserves_snapshot_history(tmp_path: Path) -> None:
    database = Database(tmp_path / "omnora.db")
    database.initialize()
    project = tmp_path / "sample-project"
    project.mkdir()
    database.save_project_snapshot(project, '{"source_files": 1}')

    registered = database.register_project(project)

    assert registered.project_path == str(project.resolve())
    assert len(database.list_project_snapshots(project)) == 1
