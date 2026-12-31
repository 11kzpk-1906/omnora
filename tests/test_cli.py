"""CLI integration tests."""

import pytest
from typer.testing import CliRunner

import omnora.cli as cli_module
from omnora import __version__
from omnora.cli import app

runner = CliRunner()


def test_version_command() -> None:
    result = runner.invoke(app, ["version"])
    assert result.exit_code == 0
    assert __version__ in result.stdout


def test_doctor_command() -> None:
    result = runner.invoke(app, ["doctor"])
    assert result.exit_code == 0
    assert "environment diagnostics" in result.stdout
    assert "Network" in result.stdout
    assert "No network requests" in result.stdout


def test_config_path_command() -> None:
    result = runner.invoke(app, ["config-path"])
    assert result.exit_code == 0
    assert "omnora" in result.stdout.lower()


def test_init_command_creates_local_database(tmp_path, monkeypatch) -> None:
    from omnora.core import config

    monkeypatch.setattr(config, "get_config_dir", lambda: tmp_path / "config")
    monkeypatch.setattr(config, "get_data_dir", lambda: tmp_path / "data")
    result = runner.invoke(app, ["init"])
    assert result.exit_code == 0
    assert (tmp_path / "data" / "omnora.sqlite3").exists()


def test_inspect_command_reports_source_metrics(tmp_path) -> None:
    (tmp_path / "sample.py").write_text("pass\n# TODO: example\n", encoding="utf-8")
    result = runner.invoke(app, ["inspect", str(tmp_path)])
    assert result.exit_code == 0
    assert "Source files analyzed" in result.stdout
    assert "TODO / FIXME markers" in result.stdout
    assert "No files were changed or uploaded" in result.stdout


def test_project_registry_cli_commands(tmp_path, monkeypatch) -> None:
    from omnora.core import config

    monkeypatch.setattr(config, "get_config_dir", lambda: tmp_path / "config")
    monkeypatch.setattr(config, "get_data_dir", lambda: tmp_path / "data")

    initialized = runner.invoke(app, ["init"])
    assert initialized.exit_code == 0

    project = tmp_path / "sample-project"
    project.mkdir()

    registered = runner.invoke(
        app,
        ["register-project", str(project), "--name", "Sample"],
    )
    assert registered.exit_code == 0
    assert "Registered project #1" in registered.stdout

    # Wide COLUMNS so Rich does not truncate the long temp path in the table.
    listed = runner.invoke(app, ["list-projects"], env={"COLUMNS": "300"})
    assert listed.exit_code == 0
    assert "Sample" in listed.stdout
    assert str(project.resolve()) in listed.stdout

    removed = runner.invoke(app, ["unregister-project", "1"])
    assert removed.exit_code == 0
    assert "Removed registration" in removed.stdout
    assert project.exists()

    listed_again = runner.invoke(app, ["list-projects"])
    assert listed_again.exit_code == 0
    assert "No projects registered" in listed_again.stdout


def test_register_project_requires_init(tmp_path, monkeypatch) -> None:
    from omnora.core import config

    monkeypatch.setattr(config, "get_config_dir", lambda: tmp_path / "config")
    monkeypatch.setattr(config, "get_data_dir", lambda: tmp_path / "data")
    result = runner.invoke(app, ["register-project", str(tmp_path)])
    assert result.exit_code == 1
    assert "omnora init" in result.stdout


def _sample_project(tmp_path):
    project = tmp_path / "sample"
    project.mkdir()
    (project / "module.py").write_text(
        "class Widget:\n"
        "    def __init__(self, size):\n"
        "        self.size = size\n"
        "\n"
        "def evaluate(expression):\n"
        "    return eval(expression)\n",
        encoding="utf-8",
    )
    return project


def test_analyze_python_command(tmp_path) -> None:
    result = runner.invoke(app, ["analyze-python", str(_sample_project(tmp_path))])
    assert result.exit_code == 0, result.stdout
    assert "Python files analyzed" in result.stdout
    assert "Read-only analysis complete" in result.stdout


def test_find_duplicates_command_reports_candidates(tmp_path) -> None:
    project = tmp_path / "dupes"
    project.mkdir()
    body = (
        "def calculate_{name}(items):\n"
        "    result = 0\n"
        "    for item in items:\n"
        "        result += item.value\n"
        "    if result > 100:\n"
        "        result = result * 0.9\n"
        "    return result\n"
    )
    (project / "one.py").write_text(body.format(name="total"), encoding="utf-8")
    (project / "two.py").write_text(body.format(name="amount"), encoding="utf-8")

    result = runner.invoke(app, ["find-duplicates", str(project)])
    assert result.exit_code == 0, result.stdout
    assert "Candidate groups" in result.stdout
    assert "not proof of identical behavior" in " ".join(result.stdout.split())


def test_health_command_text_json_and_sarif(tmp_path) -> None:
    import json

    project = _sample_project(tmp_path)
    text = runner.invoke(app, ["health", str(project)])
    assert text.exit_code == 0, text.stdout
    assert "OMNORA project health report" in text.stdout
    assert "Read-only report complete" in text.stdout

    as_json = runner.invoke(
        app, ["health", str(project), "--format", "json"], env={"COLUMNS": "300"}
    )
    assert as_json.exit_code == 0, as_json.stdout
    payload = json.loads(as_json.stdout)
    assert payload["source_files"] == 1

    as_sarif = runner.invoke(
        app, ["health", str(project), "--format", "sarif"], env={"COLUMNS": "300"}
    )
    assert as_sarif.exit_code == 0, as_sarif.stdout
    assert json.loads(as_sarif.stdout)["version"] == "2.1.0"

    bad = runner.invoke(app, ["health", str(project), "--format", "yaml"])
    assert bad.exit_code != 0


def test_discover_tests_command(tmp_path) -> None:
    project = _sample_project(tmp_path)
    tests_dir = project / "tests"
    tests_dir.mkdir()
    (tests_dir / "test_module.py").write_text(
        "def test_widget():\n    assert True\n\n"
        "class TestWidget:\n    def test_size(self):\n        assert True\n",
        encoding="utf-8",
    )
    result = runner.invoke(app, ["discover-tests", str(project)])
    assert result.exit_code == 0, result.stdout
    assert "Test files" in result.stdout
    assert "test_module.py" in result.stdout
    assert "No modules were imported" in result.stdout


def test_test_results_command_text_and_json(tmp_path) -> None:
    import json

    report_path = tmp_path / "junit.xml"
    report_path.write_text(
        '<testsuites><testsuite name="unit" tests="2">'
        '<testcase classname="sample" name="ok" time="0.25" />'
        '<testcase classname="sample" name="bad" time="1.0">'
        "<failure>nope</failure></testcase>"
        "</testsuite></testsuites>",
        encoding="utf-8",
    )
    text = runner.invoke(app, ["test-results", str(report_path)])
    assert text.exit_code == 0, text.stdout
    assert "Total test cases" in text.stdout
    assert "No tests were executed" in text.stdout

    as_json = runner.invoke(
        app, ["test-results", str(report_path), "--format", "json"], env={"COLUMNS": "300"}
    )
    assert as_json.exit_code == 0, as_json.stdout
    payload = json.loads(as_json.stdout)
    assert payload["passed"] == 1
    assert payload["failures"] == 1


def test_dependency_graph_command_text_and_json(tmp_path) -> None:
    import json

    project = tmp_path / "graph"
    project.mkdir()
    (project / "a.py").write_text("import b\n", encoding="utf-8")
    (project / "b.py").write_text("import os\n", encoding="utf-8")

    text = runner.invoke(app, ["dependency-graph", str(project)])
    assert text.exit_code == 0, text.stdout
    assert "Modules analyzed" in text.stdout
    assert "Modules were not imported or executed" in text.stdout

    as_json = runner.invoke(
        app,
        ["dependency-graph", str(project), "--format", "json"],
        env={"COLUMNS": "300"},
    )
    assert as_json.exit_code == 0, as_json.stdout
    assert json.loads(as_json.stdout)["modules_analyzed"] == 2


def test_review_patterns_command_text_and_json(tmp_path) -> None:
    import json

    project = _sample_project(tmp_path)
    text = runner.invoke(app, ["review-patterns", str(project)])
    assert text.exit_code == 0, text.stdout
    assert "Findings" in text.stdout
    assert "not automatic defect verdicts" in text.stdout

    as_json = runner.invoke(
        app, ["review-patterns", str(project), "--format", "json"], env={"COLUMNS": "300"}
    )
    assert as_json.exit_code == 0, as_json.stdout
    assert json.loads(as_json.stdout)["findings"]


def test_snapshot_and_history_commands(tmp_path, monkeypatch) -> None:
    from omnora.core import config

    monkeypatch.setattr(config, "get_config_dir", lambda: tmp_path / "config")
    monkeypatch.setattr(config, "get_data_dir", lambda: tmp_path / "data")
    project = _sample_project(tmp_path)

    before_init = runner.invoke(app, ["snapshot", str(project)])
    assert before_init.exit_code == 1
    assert "omnora init" in before_init.stdout

    assert runner.invoke(app, ["init"]).exit_code == 0
    first = runner.invoke(app, ["snapshot", str(project)])
    assert first.exit_code == 0, first.stdout
    assert "Saved project snapshot #1" in first.stdout

    history = runner.invoke(app, ["history", str(project)])
    assert history.exit_code == 0, history.stdout
    assert "Save another snapshot to compare" in history.stdout

    assert runner.invoke(app, ["snapshot", str(project)]).exit_code == 0
    history2 = runner.invoke(app, ["history", str(project)])
    assert history2.exit_code == 0, history2.stdout
    assert "Change since previous snapshot" in history2.stdout


def test_lint_and_coverage_results_commands(tmp_path) -> None:
    import json

    ruff_path = tmp_path / "ruff.json"
    ruff_path.write_text(
        json.dumps(
            [
                {
                    "code": "F401",
                    "message": "Unused import",
                    "filename": "src/app.py",
                    "location": {"row": 8, "column": 1},
                }
            ]
        ),
        encoding="utf-8",
    )
    lint = runner.invoke(app, ["lint-results", str(ruff_path)])
    assert lint.exit_code == 0, lint.stdout
    assert "Diagnostics" in lint.stdout
    assert "No linter was executed" in lint.stdout

    lint_json = runner.invoke(
        app, ["lint-results", str(ruff_path), "--format", "json"], env={"COLUMNS": "300"}
    )
    assert lint_json.exit_code == 0, lint_json.stdout
    assert json.loads(lint_json.stdout)["diagnostics"] == 1

    coverage_path = tmp_path / "coverage.xml"
    coverage_path.write_text(
        '<coverage lines-covered="75" lines-valid="100" '
        'branches-covered="12" branches-valid="20" />',
        encoding="utf-8",
    )
    cov = runner.invoke(app, ["coverage-results", str(coverage_path)])
    assert cov.exit_code == 0, cov.stdout
    assert "75/100 (75.00%)" in cov.stdout
    assert "No tests were executed" in cov.stdout


def test_plan_checks_command(tmp_path) -> None:
    import json

    project = tmp_path / "planned"
    project.mkdir()
    (project / "pyproject.toml").write_text(
        "[project]\ndependencies = ['ruff>=0.6']\n"
        "[project.optional-dependencies]\ndev = ['pytest>=8', 'mypy>=1']\n",
        encoding="utf-8",
    )
    (project / "tests").mkdir()
    text = runner.invoke(app, ["plan-checks", str(project)], env={"COLUMNS": "300"})
    assert text.exit_code == 0, text.stdout
    assert "Project types:" in text.stdout
    assert "does not execute shell commands" in " ".join(text.stdout.split())

    as_json = runner.invoke(
        app, ["plan-checks", str(project), "--format", "json"], env={"COLUMNS": "300"}
    )
    assert as_json.exit_code == 0, as_json.stdout
    commands = [step["command"] for step in json.loads(as_json.stdout)["steps"]]
    assert "python -m pytest" in commands


def test_explain_health_fails_cleanly_without_local_model(tmp_path) -> None:
    result = runner.invoke(
        app,
        [
            "explain-health",
            str(_sample_project(tmp_path)),
            "--model",
            "test-model",
            "--timeout-seconds",
            "2",
        ],
    )
    assert result.exit_code == 1
    assert "Local explanation failed" in result.stdout


def _normalized(result) -> str:
    return " ".join(result.stdout.split())


def test_registry_error_paths(tmp_path, monkeypatch) -> None:
    from omnora.core import config

    monkeypatch.setattr(config, "get_config_dir", lambda: tmp_path / "config")
    monkeypatch.setattr(config, "get_data_dir", lambda: tmp_path / "data")

    uninitialized_list = runner.invoke(app, ["list-projects"])
    assert uninitialized_list.exit_code == 1
    assert "omnora init" in uninitialized_list.stdout

    uninitialized_remove = runner.invoke(app, ["unregister-project", "1"])
    assert uninitialized_remove.exit_code == 1
    assert "omnora init" in uninitialized_remove.stdout

    assert runner.invoke(app, ["init"]).exit_code == 0
    project = tmp_path / "sample"
    project.mkdir()
    assert runner.invoke(app, ["register-project", str(project)]).exit_code == 0

    duplicate = runner.invoke(app, ["register-project", str(project)])
    assert duplicate.exit_code == 1
    assert "already registered" in _normalized(duplicate)

    missing = runner.invoke(app, ["unregister-project", "99"])
    assert missing.exit_code == 0
    assert "No registered project found with ID #99" in _normalized(missing)


def test_analyze_python_findings_table(tmp_path) -> None:
    project = tmp_path / "wide"
    project.mkdir()
    (project / "wide.py").write_text(
        "def wide(a, b, c, d, e, f, g):\n    return a + b\n", encoding="utf-8"
    )
    result = runner.invoke(app, ["analyze-python", str(project)])
    assert result.exit_code == 0, result.stdout
    assert "Explainable findings" in _normalized(result)


def test_find_duplicates_without_candidates(tmp_path) -> None:
    project = tmp_path / "unique"
    project.mkdir()
    (project / "one.py").write_text("def one():\n    return 1\n", encoding="utf-8")
    result = runner.invoke(app, ["find-duplicates", str(project)])
    assert result.exit_code == 0, result.stdout
    assert "No structural duplicate candidates found" in _normalized(result)


def test_health_without_findings(tmp_path) -> None:
    project = tmp_path / "empty"
    project.mkdir()
    result = runner.invoke(app, ["health", str(project)])
    assert result.exit_code == 0, result.stdout
    assert "No reportable signals found" in _normalized(result)


def test_report_commands_reject_bad_format_and_bad_files(tmp_path) -> None:
    xml_path = tmp_path / "bad.xml"
    xml_path.write_text("not xml", encoding="utf-8")
    json_path = tmp_path / "bad.json"
    json_path.write_text("not json", encoding="utf-8")
    project = tmp_path / "proj"
    project.mkdir()

    for command, argument in [
        ("test-results", str(xml_path)),
        ("dependency-graph", str(project)),
        ("review-patterns", str(project)),
        ("lint-results", str(json_path)),
        ("coverage-results", str(xml_path)),
        ("plan-checks", str(project)),
    ]:
        bad_format = runner.invoke(app, [command, argument, "--format", "yaml"])
        assert bad_format.exit_code == 2, (command, bad_format.output)

    bad_junit = runner.invoke(app, ["test-results", str(xml_path)])
    assert bad_junit.exit_code == 1
    assert "Test report parsing failed" in _normalized(bad_junit)

    bad_lint = runner.invoke(app, ["lint-results", str(json_path)])
    assert bad_lint.exit_code == 1
    assert "Lint report parsing failed" in _normalized(bad_lint)

    bad_coverage = runner.invoke(app, ["coverage-results", str(xml_path)])
    assert bad_coverage.exit_code == 1
    assert "Coverage report parsing failed" in _normalized(bad_coverage)


def test_dependency_graph_reports_cycles(tmp_path) -> None:
    project = tmp_path / "cyclic"
    project.mkdir()
    (project / "x.py").write_text("import y\n", encoding="utf-8")
    (project / "y.py").write_text("import x\n", encoding="utf-8")

    result = runner.invoke(app, ["dependency-graph", str(project)])
    assert result.exit_code == 0, result.stdout
    assert "Import cycles to review" in _normalized(result)
    assert "x → y" in _normalized(result)


def test_review_patterns_without_findings(tmp_path) -> None:
    project = tmp_path / "clean"
    project.mkdir()
    (project / "clean.py").write_text("value = 1\n", encoding="utf-8")
    result = runner.invoke(app, ["review-patterns", str(project)])
    assert result.exit_code == 0, result.stdout
    assert "No configured Python patterns were found" in _normalized(result)


def test_history_requires_init_and_reports_empty(tmp_path, monkeypatch) -> None:
    from omnora.core import config

    monkeypatch.setattr(config, "get_config_dir", lambda: tmp_path / "config")
    monkeypatch.setattr(config, "get_data_dir", lambda: tmp_path / "data")
    project = tmp_path / "sample"
    project.mkdir()

    before_init = runner.invoke(app, ["history", str(project)])
    assert before_init.exit_code == 1
    assert "omnora init" in before_init.stdout

    assert runner.invoke(app, ["init"]).exit_code == 0
    empty = runner.invoke(app, ["history", str(project)])
    assert empty.exit_code == 0, empty.stdout
    assert "No snapshots found" in _normalized(empty)


def test_plan_checks_without_manifests(tmp_path) -> None:
    project = tmp_path / "bare"
    project.mkdir()
    result = runner.invoke(app, ["plan-checks", str(project)])
    assert result.exit_code == 0, result.stdout
    assert "No checks could be inferred" in _normalized(result)


def test_explain_health_success_with_fake_explainer(tmp_path, monkeypatch) -> None:
    from types import SimpleNamespace

    import omnora.cli as cli_module

    class FakeExplainer:
        def __init__(self, model, **kwargs):
            self.model = model

        def explain(self, report):
            return SimpleNamespace(model=self.model, explanation="Metrics look fine.")

    monkeypatch.setattr(cli_module, "OllamaExplainer", FakeExplainer)
    project = tmp_path / "sample"
    project.mkdir()
    (project / "a.py").write_text("x = 1\n", encoding="utf-8")

    result = runner.invoke(
        app, ["explain-health", str(project), "--model", "fake-model"]
    )
    assert result.exit_code == 0, result.stdout
    assert "fake-model" in result.stdout
    assert "Metrics look fine." in result.stdout


def _raiser(message: str = "boom"):
    def _raise(*args, **kwargs):
        raise ValueError(message)

    return _raise


@pytest.mark.parametrize(
    ("command", "patched", "message"),
    [
        ("inspect", "inspect_project", "Inspection failed"),
        ("analyze-python", "analyze_python_project", "Analysis failed"),
        ("find-duplicates", "find_duplicate_python_code", "Duplicate analysis failed"),
        ("health", "build_project_health_report", "Health report failed"),
        ("discover-tests", "discover_python_tests", "Test discovery failed"),
        ("dependency-graph", "analyze_python_imports", "Dependency analysis failed"),
        ("review-patterns", "analyze_python_patterns", "Pattern analysis failed"),
        ("plan-checks", "build_workflow_plan", "Workflow plan failed"),
    ],
)
def test_command_failures_exit_1(tmp_path, monkeypatch, command, patched, message) -> None:
    project = tmp_path / "sample"
    project.mkdir()
    monkeypatch.setattr(cli_module, patched, _raiser())
    result = runner.invoke(app, [command, str(project)])
    assert result.exit_code == 1
    assert message in _normalized(result)


def test_snapshot_failure_after_init(tmp_path, monkeypatch) -> None:
    from omnora.core import config

    monkeypatch.setattr(config, "get_config_dir", lambda: tmp_path / "config")
    monkeypatch.setattr(config, "get_data_dir", lambda: tmp_path / "data")
    project = tmp_path / "sample"
    project.mkdir()
    assert runner.invoke(app, ["init"]).exit_code == 0

    monkeypatch.setattr(cli_module, "build_project_health_report", _raiser())
    result = runner.invoke(app, ["snapshot", str(project)])
    assert result.exit_code == 1
    assert "Snapshot failed" in _normalized(result)


def test_registry_listing_and_removal_failures(tmp_path, monkeypatch) -> None:
    from omnora.core import config
    from omnora.core.database import Database

    monkeypatch.setattr(config, "get_config_dir", lambda: tmp_path / "config")
    monkeypatch.setattr(config, "get_data_dir", lambda: tmp_path / "data")
    project = tmp_path / "sample"
    project.mkdir()
    assert runner.invoke(app, ["init"]).exit_code == 0
    assert runner.invoke(app, ["register-project", str(project)]).exit_code == 0

    def boom(self, *args, **kwargs):
        raise RuntimeError("db gone")

    monkeypatch.setattr(Database, "list_registered_projects", boom)
    listed = runner.invoke(app, ["list-projects"])
    assert listed.exit_code == 1
    assert "Project listing failed" in _normalized(listed)

    monkeypatch.setattr(Database, "remove_registered_project", boom)
    removed = runner.invoke(app, ["unregister-project", "1"])
    assert removed.exit_code == 1
    assert "Project unregistration failed" in _normalized(removed)


def test_history_lookup_failure(tmp_path, monkeypatch) -> None:
    from omnora.core import config
    from omnora.core.database import Database

    monkeypatch.setattr(config, "get_config_dir", lambda: tmp_path / "config")
    monkeypatch.setattr(config, "get_data_dir", lambda: tmp_path / "data")
    project = tmp_path / "sample"
    project.mkdir()
    assert runner.invoke(app, ["init"]).exit_code == 0

    def boom(self, *args, **kwargs):
        raise RuntimeError("db gone")

    monkeypatch.setattr(Database, "list_project_snapshots", boom)
    result = runner.invoke(app, ["history", str(project)])
    assert result.exit_code == 1
    assert "History lookup failed" in _normalized(result)


def test_coverage_results_json_format(tmp_path) -> None:
    import json

    coverage_path = tmp_path / "coverage.xml"
    coverage_path.write_text(
        '<coverage lines-covered="75" lines-valid="100" />', encoding="utf-8"
    )
    result = runner.invoke(
        app, ["coverage-results", str(coverage_path), "--format", "json"],
        env={"COLUMNS": "300"},
    )
    assert result.exit_code == 0, result.stdout
    assert json.loads(result.stdout)["line_percent"] == 75.0


def test_module_main_shows_help(monkeypatch) -> None:
    import runpy
    import sys

    monkeypatch.setattr(sys, "argv", ["omnora", "--help"])
    with pytest.raises(SystemExit) as excinfo:
        runpy.run_module("omnora.__main__", run_name="__main__")
    assert excinfo.value.code == 0
