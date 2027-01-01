"""Tests for explainable project risk assessment."""

import json
from pathlib import Path

import pytest
from typer.testing import CliRunner

import omnora.cli as cli_module
from omnora.cli import app
from omnora.intelligence import assess_project_risk, risk_report_to_dict
from omnora.intelligence.risk import (
    MAX_MANIFEST_BYTES,
    MAX_MANIFEST_FILES,
    SEVERITY_WEIGHTS,
    _clip,
    _iter_requirement_lines,
    _option_value,
)

runner = CliRunner()


def test_clean_project_has_low_score_and_stable_categories(tmp_path: Path) -> None:
    (tmp_path / "app.py").write_text("def add(a, b):\n    return a + b\n", encoding="utf-8")
    tests_dir = tmp_path / "tests"
    tests_dir.mkdir()
    (tests_dir / "test_app.py").write_text(
        "def test_add():\n    assert 1 == 1\n", encoding="utf-8"
    )

    report = assess_project_risk(tmp_path)

    assert report.risk_score == 0
    assert report.risk_level == "low"
    assert report.findings == ()
    assert report.findings_truncated is False
    assert len(report.categories) == 5
    assert all(item.findings == 0 and item.score_points == 0 for item in report.categories)
    assert report.root == tmp_path.resolve()


def test_requirements_manifest_risks_are_explainable(tmp_path: Path) -> None:
    (tmp_path / "requirements.txt").write_text(
        "\n".join(
            [
                "# dependency list",
                "requests",
                "flask>=2 \\",
                "    <3",
                "django==4.2",
                "pydantic==2.*",
                "-e .",
                "-r other.txt",
                "--index-url http://example.com/simple",
                "--find-links https://mirror.example.com/wheels",
                "--trusted-host example.com",
                "git+https://github.com/org/repo.git@main",
                "https://example.com/pkg.tar.gz",
                "pinned @ https://example.com/pkg.whl#sha256=abc",
                "direct-pinned @ https://example.com/pkg2.whl#sha256=def",
                "--extra-index-url=https://secure.example.com/simple",
                "-e git+http://example.com/pkg.git",
                "malformed requirement !!!",
                "!!!bad",
                "; python_version < '3.12'",
                "legacy (==1.0)",
                "--no-binary :all:",
                "https://example.com/" + "a" * 200,
            ]
        ),
        encoding="utf-8",
    )

    report = assess_project_risk(tmp_path)
    rules = [item.rule_id for item in report.findings]

    assert rules.count("RISK-DEP-UNPINNED") == 1
    assert rules.count("RISK-DEP-RANGE") == 1
    assert rules.count("RISK-DEP-WILDCARD") == 1
    assert rules.count("RISK-CONFIG-INSECURE-INDEX") == 1
    assert rules.count("RISK-CONFIG-TRUSTED-HOST") == 1
    assert rules.count("RISK-DEP-UNPINNED-SOURCE") == 3
    assert rules.count("RISK-DEP-INSECURE-SOURCE") == 1
    unpinned = next(item for item in report.findings if item.rule_id == "RISK-DEP-UNPINNED")
    assert unpinned.locations == ("requirements.txt:2",)
    assert unpinned.category == "dependencies"
    assert unpinned.recommendation
    long_source = next(
        item for item in report.findings if "..." in item.detail
    )
    assert len(long_source.detail) < 400
    assert _clip("x" * 200) == "x" * 157 + "..."


def test_unreadable_and_oversized_requirement_manifests(tmp_path: Path) -> None:
    (tmp_path / "requirements-binary.txt").write_bytes(b"\xff\xfe")
    (tmp_path / "requirements-huge.txt").write_bytes(b"#" * (MAX_MANIFEST_BYTES + 1))

    report = assess_project_risk(tmp_path)
    unreadable = [
        item for item in report.findings if item.rule_id == "RISK-CONFIG-UNREADABLE"
    ]

    assert len(unreadable) == 2
    assert {item.title for item in unreadable} == {
        "requirements-binary.txt could not be read",
        "requirements-huge.txt could not be read",
    }


def test_pyproject_manifest_risks_and_parse_failures(tmp_path: Path) -> None:
    (tmp_path / "pyproject.toml").write_text(
        "\n".join(
            [
                "[project]",
                'name = "sample"',
                'version = "0.1.0"',
                "dependencies = [",
                '  "requests>=2",',
                '  "flask==3.1.0",',
                '  "pydantic",',
                '  "a[b]==1.0.*",',
                '  "pkg @ https://example.com/pkg.whl#sha256=abc",',
                "  42,",
                "]",
                "[project.optional-dependencies]",
                'dev = ["pytest>=8", "ruff==0.6.0"]',
                'not-a-list = "ignored"',
                "[dependency-groups]",
                'dev = ["hypothesis>=6", {include-group = "docs"}]',
                "other = 5",
            ]
        ),
        encoding="utf-8",
    )

    report = assess_project_risk(tmp_path)
    rules = [item.rule_id for item in report.findings]

    assert rules.count("RISK-DEP-RANGE") == 3
    assert rules.count("RISK-DEP-UNPINNED") == 1
    assert rules.count("RISK-DEP-WILDCARD") == 1
    assert all(item.locations == ("pyproject.toml",) for item in report.findings)

    (tmp_path / "pyproject.toml").write_text("project = [\n", encoding="utf-8")
    invalid = assess_project_risk(tmp_path)
    assert [item.rule_id for item in invalid.findings] == ["RISK-CONFIG-INVALID-TOML"]
    assert invalid.findings[0].severity == "high"
    assert invalid.risk_score == 25
    assert invalid.risk_level == "moderate"

    (tmp_path / "pyproject.toml").write_bytes(b"\xff\xfe")
    unreadable = assess_project_risk(tmp_path)
    assert [item.rule_id for item in unreadable.findings] == ["RISK-CONFIG-UNREADABLE"]

    (tmp_path / "pyproject.toml").write_bytes(b"#" * (MAX_MANIFEST_BYTES + 1))
    oversized = assess_project_risk(tmp_path)
    assert [item.rule_id for item in oversized.findings] == ["RISK-CONFIG-UNREADABLE"]


def test_env_file_is_flagged_only_when_not_gitignored(tmp_path: Path) -> None:
    secret = "super-secret-value"
    (tmp_path / ".env").write_text(f"SECRET_TOKEN={secret}\n", encoding="utf-8")

    exposed = assess_project_risk(tmp_path)
    assert [item.rule_id for item in exposed.findings] == ["RISK-CONFIG-ENV-UNIGNORED"]
    assert exposed.findings[0].severity == "high"
    assert secret not in json.dumps(risk_report_to_dict(exposed))

    (tmp_path / ".gitignore").write_text("# ignore env\n\n.env*\n", encoding="utf-8")
    assert assess_project_risk(tmp_path).findings == ()

    (tmp_path / ".gitignore").write_text(".env\n!.env\n", encoding="utf-8")
    assert [item.rule_id for item in assess_project_risk(tmp_path).findings] == [
        "RISK-CONFIG-ENV-UNIGNORED"
    ]

    (tmp_path / ".gitignore").write_text("logs/\nREADME.md\n", encoding="utf-8")
    assert [item.rule_id for item in assess_project_risk(tmp_path).findings] == [
        "RISK-CONFIG-ENV-UNIGNORED"
    ]


def test_code_signals_feed_the_risk_score(tmp_path: Path) -> None:
    (tmp_path / "a.py").write_text(
        "from b import helper\n"
        "\n"
        "def run(items=[]):\n"
        "    try:\n"
        '        return eval("1")\n'
        "    except Exception:\n"
        "        pass\n"
        "\n"
        "def wide(a, b, c, d, e, f, g):\n"
        "    return a\n",
        encoding="utf-8",
    )
    (tmp_path / "b.py").write_text("from a import run\n", encoding="utf-8")

    report = assess_project_risk(tmp_path)
    rules = {item.rule_id for item in report.findings}

    assert "RISK-CODE-PY001" in rules
    assert "RISK-CODE-PY002" in rules
    assert "RISK-CODE-PY003" in rules
    assert "RISK-CODE-PY004" in rules
    assert "RISK-CODE-MAINTAINABILITY" in rules
    assert "RISK-DEP-CYCLE" in rules
    assert "RISK-TEST-NONE" in rules
    cycle = next(item for item in report.findings if item.rule_id == "RISK-DEP-CYCLE")
    assert cycle.locations == ("a", "b")
    expected_score = min(
        100, sum(SEVERITY_WEIGHTS[item.severity] for item in report.findings)
    )
    assert report.risk_score == expected_score
    assert report.high == 1
    assert report.risk_level == "elevated"
    assert risk_report_to_dict(report) == risk_report_to_dict(assess_project_risk(tmp_path))


@pytest.mark.parametrize(
    ("score", "level"),
    [(0, "low"), (19, "low"), (20, "moderate"), (49, "moderate"), (50, "elevated"),
     (79, "elevated"), (80, "high"), (100, "high")],
)
def test_risk_level_bands(tmp_path: Path, monkeypatch, score: int, level: str) -> None:
    from omnora.intelligence import risk

    monkeypatch.setattr(risk, "SEVERITY_WEIGHTS", {"high": score, "medium": 0, "low": 0,
                                                   "info": 0})
    (tmp_path / "bad.py").write_text('eval("1")\n', encoding="utf-8")
    tests_dir = tmp_path / "tests"
    tests_dir.mkdir()
    (tests_dir / "test_bad.py").write_text("def test_ok():\n    pass\n", encoding="utf-8")

    report = risk.assess_project_risk(tmp_path)

    assert report.risk_score == score
    assert report.risk_level == level


def test_incomplete_analysis_is_reported(tmp_path: Path) -> None:
    (tmp_path / "broken.py").write_text("def broken(:\n", encoding="utf-8")

    report = assess_project_risk(tmp_path)

    coverage = [item for item in report.findings if item.rule_id == "RISK-COVERAGE-INCOMPLETE"]
    assert len(coverage) == 1
    assert coverage[0].severity == "medium"
    assert report.syntax_errors == 1
    assert report.files_skipped >= 1


def test_small_budgets_skip_files_and_report_coverage(tmp_path: Path) -> None:
    (tmp_path / "large.py").write_text("def ready():\n    return True\n", encoding="utf-8")

    report = assess_project_risk(tmp_path, max_file_bytes=5, max_total_bytes=100)

    assert report.findings_truncated is False
    assert any(item.rule_id == "RISK-COVERAGE-INCOMPLETE" for item in report.findings)
    assert report.files_skipped >= 1


def test_findings_are_prioritized_and_truncated(tmp_path: Path) -> None:
    (tmp_path / "many.py").write_text(
        'def collect(items=[]):\n    eval("1")\n    return items\n', encoding="utf-8"
    )

    report = assess_project_risk(tmp_path, max_findings=1)

    assert report.findings_truncated is True
    assert len(report.findings) == 1
    assert report.findings[0].severity == "high"
    assert report.findings[0].rule_id == "RISK-CODE-PY004"
    assert report.risk_score == 25


def test_manifest_file_limit_is_enforced(tmp_path: Path) -> None:
    for index in range(MAX_MANIFEST_FILES + 1):
        (tmp_path / f"requirements-{index:02d}.txt").write_text(
            "requests\n" if index in {0, MAX_MANIFEST_FILES} else "pinned==1.0\n",
            encoding="utf-8",
        )

    report = assess_project_risk(tmp_path)
    rules = [item.rule_id for item in report.findings]

    assert rules.count("RISK-CONFIG-MANIFEST-LIMIT") == 1
    assert rules.count("RISK-DEP-UNPINNED") == 1
    limit = next(item for item in report.findings if item.rule_id == "RISK-CONFIG-MANIFEST-LIMIT")
    assert limit.category == "configuration"
    assert limit.locations == ()


def test_requirement_line_and_option_helpers() -> None:
    entries = _iter_requirement_lines(
        "# comment\nrequests>=2 \\\n# inline\n  <3\n\n--index-url=x\n"
    )
    assert entries == [(2, "requests>=2 <3"), (6, "--index-url=x")]
    assert _iter_requirement_lines("requests>=2 \\\n") == [(1, "requests>=2")]

    assert _option_value("--index-url", "--index-url") == ""
    assert _option_value("--index-url=https://x", "--index-url") == "https://x"
    assert _option_value("--index-url https://x", "--index-url") == "https://x"
    assert _option_value("other", "--index-url") is None


def test_input_validation(tmp_path: Path) -> None:
    with pytest.raises(FileNotFoundError):
        assess_project_risk(tmp_path / "missing")
    target = tmp_path / "file.txt"
    target.write_text("x", encoding="utf-8")
    with pytest.raises(NotADirectoryError):
        assess_project_risk(target)
    with pytest.raises(ValueError):
        assess_project_risk(tmp_path, max_files=0)
    with pytest.raises(ValueError):
        assess_project_risk(tmp_path, max_findings=0)


def test_assess_risk_command_text_json_and_errors(tmp_path: Path, monkeypatch) -> None:
    project = tmp_path / "sample"
    project.mkdir()
    (project / "app.py").write_text('eval("1")\n', encoding="utf-8")

    text = runner.invoke(app, ["assess-risk", str(project)], env={"COLUMNS": "300"})
    assert text.exit_code == 0, text.stdout
    assert "OMNORA project risk assessment" in text.stdout
    assert "Risk score (advisory)" in text.stdout
    assert "Risk findings" in text.stdout
    assert "not proof of safety" in text.stdout

    as_json = runner.invoke(
        app, ["assess-risk", str(project), "--format", "json"], env={"COLUMNS": "300"}
    )
    assert as_json.exit_code == 0, as_json.stdout
    payload = json.loads(as_json.stdout)
    assert payload["root"] == str(project.resolve())
    assert payload["risk_score"] > 0
    assert payload["findings"]

    clean = tmp_path / "clean"
    clean.mkdir()
    no_findings = runner.invoke(app, ["assess-risk", str(clean)])
    assert no_findings.exit_code == 0, no_findings.stdout
    assert "No configured risk signals were detected" in no_findings.stdout

    bad_format = runner.invoke(app, ["assess-risk", str(project), "--format", "yaml"])
    assert bad_format.exit_code == 2

    def fail(_path: object) -> object:
        raise OSError("boom")

    monkeypatch.setattr(cli_module, "assess_project_risk", fail)
    failed = runner.invoke(app, ["assess-risk", str(project)])
    assert failed.exit_code == 1
    assert "Risk assessment failed" in failed.stdout
