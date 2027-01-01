"""Explainable, bounded local project risk assessment.

Risk findings combine static analysis of Python source with root-level
dependency manifests and configuration checks. Nothing is installed, imported,
executed, or sent over the network. The risk score is an advisory review
priority, not proof that a project is safe or unsafe.
"""

from __future__ import annotations

import fnmatch
import re
import tomllib
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Literal

from omnora.intelligence._bounded_files import (
    MAX_FILE_BYTES,
    MAX_FILES,
    MAX_TOTAL_BYTES,
    FileLimitExceeded,
    read_bounded_bytes,
)
from omnora.intelligence.dependencies import DependencyGraphReport, analyze_python_imports
from omnora.intelligence.maintainability import PythonAnalysisReport, analyze_python_project
from omnora.intelligence.patterns import PatternReport, analyze_python_patterns
from omnora.intelligence.test_discovery import discover_python_tests

RiskSeverity = Literal["high", "medium", "low", "info"]
RiskCategory = Literal[
    "configuration",
    "dependencies",
    "code",
    "testing",
    "analysis-coverage",
]

SEVERITY_WEIGHTS: dict[RiskSeverity, int] = {
    "high": 25,
    "medium": 10,
    "low": 3,
    "info": 0,
}
MAX_MANIFEST_BYTES = 1_000_000
MAX_MANIFEST_FILES = 20
MAX_RISK_FINDINGS = 200

_SEVERITY_ORDER: dict[RiskSeverity, int] = {
    "high": 0,
    "medium": 1,
    "low": 2,
    "info": 3,
}
_CATEGORY_ORDER: dict[RiskCategory, int] = {
    "configuration": 0,
    "dependencies": 1,
    "code": 2,
    "testing": 3,
    "analysis-coverage": 4,
}

_PATTERN_RISK: dict[str, tuple[RiskSeverity, str]] = {
    "PY001": ("medium", "Mutable default argument"),
    "PY002": ("medium", "Broad exception handling"),
    "PY003": ("medium", "Swallowed exception"),
    "PY004": ("high", "Dynamic code execution"),
    "PY005": ("low", "Runtime assert in non-test code"),
}

_INDEX_OPTIONS = ("--index-url", "--extra-index-url", "--find-links", "-i", "-f")
_SKIP_OPTIONS = ("-r", "--requirement", "-c", "--constraint")


@dataclass(frozen=True, slots=True)
class RiskFinding:
    """One explainable risk observation with evidence and a next step."""

    rule_id: str
    category: RiskCategory
    severity: RiskSeverity
    title: str
    detail: str
    recommendation: str
    locations: tuple[str, ...] = ()


@dataclass(frozen=True, slots=True)
class RiskCategorySummary:
    """Risk contribution grouped by category."""

    category: RiskCategory
    findings: int
    score_points: int


@dataclass(frozen=True, slots=True)
class ProjectRiskReport:
    """Bounded, explainable project risk assessment."""

    root: Path
    risk_score: int
    risk_level: str
    high: int
    medium: int
    low: int
    info: int
    findings_truncated: bool
    files_skipped: int
    syntax_errors: int
    findings: tuple[RiskFinding, ...]
    categories: tuple[RiskCategorySummary, ...]


def _risk_level(score: int) -> str:
    if score >= 80:
        return "high"
    if score >= 50:
        return "elevated"
    if score >= 20:
        return "moderate"
    return "low"


def _clip(text: str, limit: int = 160) -> str:
    if len(text) <= limit:
        return text
    return text[: limit - 3] + "..."


def _read_manifest_text(path: Path) -> str | None:
    try:
        raw = read_bounded_bytes(path, max_bytes=MAX_MANIFEST_BYTES)
    except (OSError, FileLimitExceeded):
        return None
    try:
        return raw.decode("utf-8")
    except UnicodeError:
        return None


def _unreadable_manifest(filename: str) -> RiskFinding:
    return RiskFinding(
        "RISK-CONFIG-UNREADABLE",
        "configuration",
        "medium",
        f"{filename} could not be read",
        f"{filename} is unreadable, non-UTF-8, or exceeds the 1 MB manifest limit.",
        "Inspect the manifest so dependency and configuration risks can be reviewed.",
        (filename,),
    )


def _iter_pyproject_requirements(data: dict[str, object]) -> list[tuple[str, str]]:
    """Extract dependency strings from common project tables without resolving them."""
    requirements: list[tuple[str, str]] = []
    project = data.get("project")
    if isinstance(project, dict):
        dependencies = project.get("dependencies")
        if isinstance(dependencies, list):
            requirements.extend(
                ("[project].dependencies", item)
                for item in dependencies
                if isinstance(item, str)
            )
        optional = project.get("optional-dependencies")
        if isinstance(optional, dict):
            for group, items in sorted(optional.items()):
                if isinstance(items, list):
                    requirements.extend(
                        (f"[project.optional-dependencies].{group}", item)
                        for item in items
                        if isinstance(item, str)
                    )
    groups = data.get("dependency-groups")
    if isinstance(groups, dict):
        for group, items in sorted(groups.items()):
            if isinstance(items, list):
                requirements.extend(
                    (f"[dependency-groups].{group}", item)
                    for item in items
                    if isinstance(item, str)
                )
    return requirements


def _scan_pyproject(project: Path) -> list[RiskFinding]:
    path = project / "pyproject.toml"
    if path.is_symlink() or not path.is_file():
        return []
    source = _read_manifest_text(path)
    if source is None:
        return [_unreadable_manifest("pyproject.toml")]
    try:
        data: dict[str, object] = tomllib.loads(source)
    except tomllib.TOMLDecodeError as exc:
        return [
            RiskFinding(
                "RISK-CONFIG-INVALID-TOML",
                "configuration",
                "high",
                "pyproject.toml is not valid TOML",
                f"pyproject.toml could not be parsed: {exc}",
                "Fix the manifest syntax; broken manifests can fail builds and "
                "dependency resolution.",
                ("pyproject.toml",),
            )
        ]
    findings: list[RiskFinding] = []
    for section, spec in _iter_pyproject_requirements(data):
        finding = _requirement_finding(
            spec,
            location="pyproject.toml",
            source=f"pyproject.toml {section}",
        )
        if finding is not None:
            findings.append(finding)
    return findings


def _option_value(line: str, option: str) -> str | None:
    if line == option:
        return ""
    if line.startswith(option + "="):
        return line[len(option) + 1 :].strip()
    if line.startswith(option + " "):
        return line[len(option) + 1 :].strip()
    return None


def _looks_like_direct_reference(spec: str) -> bool:
    return spec.lower().startswith(
        ("http://", "https://", "git+", "hg+", "svn+", "bzr+")
    )


def _direct_url_finding(url: str, *, location: str, source: str) -> RiskFinding | None:
    lowered = url.lower()
    if re.match(r"^(?:[a-z0-9]+\+)?http://", lowered):
        return RiskFinding(
            "RISK-DEP-INSECURE-SOURCE",
            "dependencies",
            "medium",
            "Dependency is fetched over unencrypted HTTP",
            f"{source} references '{_clip(url)}' over http://.",
            "Use HTTPS or a pinned local artifact with a verified hash.",
            (location,),
        )
    immutable = bool(
        re.search(r"@(?:[0-9a-fA-F]{40}|[0-9a-fA-F]{64})(?:[#?].*)?$", url)
        or "#sha256=" in lowered
    )
    if immutable:
        return None
    return RiskFinding(
        "RISK-DEP-UNPINNED-SOURCE",
        "dependencies",
        "medium",
        "Direct dependency source is not pinned",
        f"{source} references '{_clip(url)}' without an immutable commit or hash.",
        "Pin the reference to a full commit hash or artifact hash so resolved code "
        "cannot change silently.",
        (location,),
    )


def _requirement_finding(spec: str, *, location: str, source: str) -> RiskFinding | None:
    main = spec.strip().split(";", 1)[0].strip()
    if not main:
        return None
    if _looks_like_direct_reference(main):
        return _direct_url_finding(main, location=location, source=source)
    at_match = re.match(
        r"^[A-Za-z0-9][A-Za-z0-9._-]*(?:\[[^\]]*\])?\s*@\s*(\S.*)$", main
    )
    if at_match is not None:
        return _direct_url_finding(at_match.group(1).strip(), location=location, source=source)
    match = re.match(r"^[A-Za-z0-9][A-Za-z0-9._-]*(?:\[[^\]]*\])?\s*(.*)$", main)
    if match is None:
        return None
    version = match.group(1).strip()
    if version.startswith("(") and version.endswith(")"):
        version = version[1:-1].strip()
    if version and version[0] not in "<>=!~":
        return None
    if not version:
        return RiskFinding(
            "RISK-DEP-UNPINNED",
            "dependencies",
            "medium",
            "Dependency has no version constraint",
            f"{source} declares '{_clip(main)}' without a version constraint.",
            "Add an explicit version range and commit a lockfile so installs are "
            "reproducible.",
            (location,),
        )
    if "*" in version:
        return RiskFinding(
            "RISK-DEP-WILDCARD",
            "dependencies",
            "medium",
            "Dependency uses a wildcard version constraint",
            f"{source} declares '{_clip(main)}' with a wildcard version.",
            "Replace wildcard or latest-version specs with an exact pin or bounded "
            "range plus a lockfile.",
            (location,),
        )
    if "==" in version:
        return None
    return RiskFinding(
        "RISK-DEP-RANGE",
        "dependencies",
        "low",
        "Dependency uses a version range",
        f"{source} declares '{_clip(main)}' without an exact pin.",
        "Commit a lockfile or pin exact versions for reproducible, reviewable builds.",
        (location,),
    )


def _iter_requirement_lines(source: str) -> list[tuple[int, str]]:
    """Return logical requirement lines with their starting line number."""
    entries: list[tuple[int, str]] = []
    pending = ""
    pending_line = 0
    for line_number, raw_line in enumerate(source.splitlines(), start=1):
        line = raw_line.strip()
        if not pending:
            if not line or line.startswith("#"):
                continue
            pending_line = line_number
        elif not line or line.startswith("#"):
            continue
        line = re.split(r"\s+#", line, maxsplit=1)[0].strip()
        if line.endswith("\\"):
            pending = f"{pending} {line[:-1].strip()}".strip()
            continue
        combined = f"{pending} {line}".strip()
        pending = ""
        if combined:
            entries.append((pending_line, combined))
    if pending:
        entries.append((pending_line, pending))
    return entries


def _scan_requirement_line(line: str, *, filename: str, line_number: int) -> list[RiskFinding]:
    location = f"{filename}:{line_number}"
    for option in _INDEX_OPTIONS:
        value = _option_value(line, option)
        if value is not None:
            if value.lower().startswith("http://"):
                return [
                    RiskFinding(
                        "RISK-CONFIG-INSECURE-INDEX",
                        "configuration",
                        "medium",
                        "Dependency source uses unencrypted HTTP",
                        f"{location} configures '{option}' with an http:// URL.",
                        "Use an HTTPS package index or a trusted local mirror to protect "
                        "downloaded packages.",
                        (location,),
                    )
                ]
            return []
    for option in _SKIP_OPTIONS:
        if _option_value(line, option) is not None:
            return []
    if _option_value(line, "--trusted-host") is not None:
        return [
            RiskFinding(
                "RISK-CONFIG-TRUSTED-HOST",
                "configuration",
                "medium",
                "TLS verification is disabled for a package host",
                f"{location} passes --trusted-host to pip.",
                "Remove --trusted-host and fix TLS certificates or use an HTTPS source.",
                (location,),
            )
        ]
    editable = _option_value(line, "-e")
    if editable is None:
        editable = _option_value(line, "--editable")
    if editable is not None:
        if "://" not in editable and not _looks_like_direct_reference(editable):
            return []
        line = editable
    if line.startswith("-"):
        return []
    finding = _requirement_finding(line, location=location, source=location)
    return [finding] if finding is not None else []


def _scan_requirements_files(project: Path) -> list[RiskFinding]:
    candidates = sorted(
        path
        for path in project.glob("requirements*.txt")
        if not path.is_symlink() and path.is_file()
    )
    findings: list[RiskFinding] = []
    if len(candidates) > MAX_MANIFEST_FILES:
        findings.append(
            RiskFinding(
                "RISK-CONFIG-MANIFEST-LIMIT",
                "configuration",
                "low",
                "Additional manifest files were not scanned",
                f"Found {len(candidates)} requirements*.txt files; only the first "
                f"{MAX_MANIFEST_FILES} were scanned.",
                "Consolidate dependency manifests or review the remaining files manually.",
            )
        )
        candidates = candidates[:MAX_MANIFEST_FILES]
    for path in candidates:
        filename = path.name
        source = _read_manifest_text(path)
        if source is None:
            findings.append(_unreadable_manifest(filename))
            continue
        for line_number, line in _iter_requirement_lines(source):
            findings.extend(
                _scan_requirement_line(line, filename=filename, line_number=line_number)
            )
    return findings


def _env_is_ignored(gitignore_text: str) -> bool:
    ignored = False
    for raw_line in gitignore_text.splitlines():
        pattern = raw_line.strip()
        if not pattern or pattern.startswith("#"):
            continue
        negated = pattern.startswith("!")
        if negated:
            pattern = pattern[1:].strip()
        pattern = pattern.lstrip("/")
        if not pattern or pattern.endswith("/"):
            continue
        candidates = {pattern, pattern.replace("**/", "")}
        if any(fnmatch.fnmatchcase(".env", candidate) for candidate in candidates):
            ignored = not negated
    return ignored


def _scan_env_exposure(project: Path) -> list[RiskFinding]:
    """Check only filenames and .gitignore patterns; never read .env contents."""
    env_path = project / ".env"
    if env_path.is_symlink() or not env_path.is_file():
        return []
    gitignore = project / ".gitignore"
    ignored = False
    if not gitignore.is_symlink() and gitignore.is_file():
        text = _read_manifest_text(gitignore)
        if text is not None:
            ignored = _env_is_ignored(text)
    if ignored:
        return []
    return [
        RiskFinding(
            "RISK-CONFIG-ENV-UNIGNORED",
            "configuration",
            "high",
            "Environment file is present and not ignored",
            "A .env file exists at the project root and is not ignored by .gitignore.",
            "Add .env to .gitignore, confirm it is untracked, and rotate any real "
            "secrets it contains.",
            (".env",),
        )
    ]


def _pattern_risk_findings(patterns: PatternReport) -> list[RiskFinding]:
    findings: list[RiskFinding] = []
    for item in patterns.findings:
        severity, title = _PATTERN_RISK.get(
            item.rule_id, ("low", f"Python pattern {item.rule_id}")
        )
        location = f"{item.path}:{item.line}"
        findings.append(
            RiskFinding(
                f"RISK-CODE-{item.rule_id}",
                "code",
                severity,
                title,
                f"{location} — {item.message}",
                item.recommendation,
                (location,),
            )
        )
    return findings


def _maintainability_risk_findings(
    maintainability: PythonAnalysisReport,
) -> list[RiskFinding]:
    findings: list[RiskFinding] = []
    for item in maintainability.findings:
        location = f"{item.path}:{item.line}"
        findings.append(
            RiskFinding(
                "RISK-CODE-MAINTAINABILITY",
                "code",
                "low",
                f"Maintainability signal: {item.subject}",
                f"{location} — {item.message}",
                item.recommendation,
                (location,),
            )
        )
    return findings


def _cycle_risk_findings(dependencies: DependencyGraphReport) -> list[RiskFinding]:
    findings: list[RiskFinding] = []
    for cycle in dependencies.cycles:
        modules = " <-> ".join(cycle.modules)
        findings.append(
            RiskFinding(
                "RISK-DEP-CYCLE",
                "dependencies",
                "medium",
                "Local import cycle",
                f"Modules import one another in a cycle: {modules}.",
                "Break the cycle by extracting shared code into a lower-level module "
                "or inverting one dependency.",
                cycle.modules,
            )
        )
    return findings


def assess_project_risk(
    root: Path | str,
    *,
    max_files: int = MAX_FILES,
    max_file_bytes: int = MAX_FILE_BYTES,
    max_total_bytes: int = MAX_TOTAL_BYTES,
    max_findings: int = MAX_RISK_FINDINGS,
) -> ProjectRiskReport:
    """Assess bounded, explainable risk signals without executing project code.

    The score is the capped sum of severity weights (high=25, medium=10, low=3,
    info=0). It expresses review priority only; it is not proof of safety.
    """
    project = Path(root).expanduser()
    if not project.exists():
        raise FileNotFoundError(f"Project path does not exist: {project}")
    if not project.is_dir():
        raise NotADirectoryError(f"Project path is not a directory: {project}")
    if min(max_files, max_file_bytes, max_total_bytes, max_findings) < 1:
        raise ValueError("Analysis limits must be positive integers.")

    maintainability = analyze_python_project(
        project,
        max_files=max_files,
        max_file_bytes=max_file_bytes,
        max_total_bytes=max_total_bytes,
    )
    patterns = analyze_python_patterns(
        project,
        max_files=max_files,
        max_file_bytes=max_file_bytes,
        max_total_bytes=max_total_bytes,
    )
    dependencies = analyze_python_imports(
        project,
        max_files=max_files,
        max_file_bytes=max_file_bytes,
        max_total_bytes=max_total_bytes,
    )
    tests = discover_python_tests(
        project,
        max_files=max_files,
        max_file_bytes=max_file_bytes,
        max_total_bytes=max_total_bytes,
    )

    findings: list[RiskFinding] = []
    findings.extend(_scan_pyproject(project))
    findings.extend(_scan_requirements_files(project))
    findings.extend(_scan_env_exposure(project))
    findings.extend(_pattern_risk_findings(patterns))
    findings.extend(_maintainability_risk_findings(maintainability))
    findings.extend(_cycle_risk_findings(dependencies))

    if maintainability.files_analyzed > 0 and (
        tests.test_files == 0 or tests.test_functions + tests.test_classes == 0
    ):
        findings.append(
            RiskFinding(
                "RISK-TEST-NONE",
                "testing",
                "medium",
                "No Python tests discovered",
                f"Analyzed {maintainability.files_analyzed} Python file(s) but "
                "discovered no test functions or test classes.",
                "Add focused tests for the highest-risk behavior and wire them into "
                "a check plan.",
            )
        )

    files_skipped = max(
        maintainability.files_skipped,
        patterns.files_skipped,
        dependencies.files_skipped,
        tests.files_skipped,
    )
    syntax_errors = max(
        maintainability.syntax_errors,
        patterns.syntax_errors,
        dependencies.syntax_errors,
        tests.syntax_errors,
    )
    if files_skipped or syntax_errors or patterns.findings_truncated:
        findings.append(
            RiskFinding(
                "RISK-COVERAGE-INCOMPLETE",
                "analysis-coverage",
                "medium",
                "Risk assessment is incomplete",
                f"{files_skipped} file(s) skipped, {syntax_errors} syntax error(s) "
                f"encountered, pattern findings truncated: "
                f"{patterns.findings_truncated}.",
                "Review skipped files, scan limits, and syntax errors before treating "
                "this assessment as complete.",
            )
        )

    findings.sort(
        key=lambda item: (
            _SEVERITY_ORDER[item.severity],
            _CATEGORY_ORDER[item.category],
            item.rule_id,
            item.title,
            item.locations,
        )
    )
    findings_truncated = len(findings) > max_findings
    selected = tuple(findings[:max_findings])

    high = sum(1 for item in selected if item.severity == "high")
    medium = sum(1 for item in selected if item.severity == "medium")
    low = sum(1 for item in selected if item.severity == "low")
    info = sum(1 for item in selected if item.severity == "info")

    score_points: dict[RiskCategory, int] = {category: 0 for category in _CATEGORY_ORDER}
    finding_counts: dict[RiskCategory, int] = {category: 0 for category in _CATEGORY_ORDER}
    for item in selected:
        score_points[item.category] += SEVERITY_WEIGHTS[item.severity]
        finding_counts[item.category] += 1
    risk_score = min(100, sum(score_points.values()))
    categories = tuple(
        RiskCategorySummary(category, finding_counts[category], score_points[category])
        for category in _CATEGORY_ORDER
    )
    return ProjectRiskReport(
        root=project.resolve(),
        risk_score=risk_score,
        risk_level=_risk_level(risk_score),
        high=high,
        medium=medium,
        low=low,
        info=info,
        findings_truncated=findings_truncated,
        files_skipped=files_skipped,
        syntax_errors=syntax_errors,
        findings=selected,
        categories=categories,
    )


def risk_report_to_dict(report: ProjectRiskReport) -> dict[str, object]:
    """Convert a risk report into JSON-compatible plain Python values."""
    result = asdict(report)
    result["root"] = str(report.root)
    return result
