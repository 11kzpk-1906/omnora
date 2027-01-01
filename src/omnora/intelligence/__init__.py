"""Optional, local-first code intelligence capabilities."""

from omnora.intelligence.dependencies import (
    DependencyGraphReport,
    ImportCycle,
    ModuleDependency,
    analyze_python_imports,
)
from omnora.intelligence.duplicates import (
    DuplicateCodeGroup,
    DuplicateCodeReport,
    DuplicateLocation,
    find_duplicate_python_code,
)
from omnora.intelligence.explain import LocalExplanation, OllamaExplainer
from omnora.intelligence.health import (
    HealthFinding,
    ProjectHealthReport,
    build_project_health_report,
    project_health_to_dict,
    project_health_to_sarif,
)
from omnora.intelligence.inspector import InspectionReport, inspect_project
from omnora.intelligence.maintainability import (
    MaintainabilityFinding,
    PythonAnalysisReport,
    analyze_python_project,
)
from omnora.intelligence.patterns import (
    PatternFinding,
    PatternReport,
    analyze_python_patterns,
    pattern_report_to_dict,
)
from omnora.intelligence.risk import (
    ProjectRiskReport,
    RiskCategorySummary,
    RiskFinding,
    assess_project_risk,
    risk_report_to_dict,
)
from omnora.intelligence.test_discovery import (
    TestDiscoveryReport,
    TestFile,
    discover_python_tests,
)
from omnora.intelligence.test_results import (
    TestResultReport,
    parse_junit_report,
    result_report_to_dict,
    result_report_to_json,
)
from omnora.intelligence.tool_reports import (
    CoverageReport,
    LintDiagnostic,
    RuffLintReport,
    coverage_report_to_dict,
    parse_coverage_xml_report,
    parse_ruff_json_report,
    ruff_report_to_dict,
)
from omnora.intelligence.workflow import (
    WorkflowPlanReport,
    WorkflowStep,
    build_workflow_plan,
    workflow_plan_to_dict,
)

__all__ = [
    "DependencyGraphReport",
    "DuplicateCodeGroup",
    "DuplicateCodeReport",
    "DuplicateLocation",
    "HealthFinding",
    "ImportCycle",
    "InspectionReport",
    "MaintainabilityFinding",
    "ModuleDependency",
    "PatternFinding",
    "PatternReport",
    "ProjectHealthReport",
    "ProjectRiskReport",
    "PythonAnalysisReport",
    "RiskCategorySummary",
    "RiskFinding",
    "TestDiscoveryReport",
    "TestFile",
    "TestResultReport",
    "CoverageReport",
    "LintDiagnostic",
    "LocalExplanation",
    "OllamaExplainer",
    "RuffLintReport",
    "WorkflowPlanReport",
    "WorkflowStep",
    "analyze_python_imports",
    "analyze_python_patterns",
    "analyze_python_project",
    "assess_project_risk",
    "build_project_health_report",
    "discover_python_tests",
    "find_duplicate_python_code",
    "inspect_project",
    "parse_junit_report",
    "pattern_report_to_dict",
    "project_health_to_dict",
    "project_health_to_sarif",
    "result_report_to_dict",
    "result_report_to_json",
    "risk_report_to_dict",
    "coverage_report_to_dict",
    "parse_coverage_xml_report",
    "parse_ruff_json_report",
    "ruff_report_to_dict",
    "build_workflow_plan",
    "workflow_plan_to_dict",
]
