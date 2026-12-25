"""Optional, local-first code intelligence capabilities."""

from omnora.intelligence.dependencies import (\n    DependencyGraphReport,\n    ImportCycle,\n    ModuleDependency,\n    analyze_python_imports,\n)\nfrom omnora.intelligence.duplicates import (
    DuplicateCodeGroup,
    DuplicateCodeReport,
    DuplicateLocation,
    find_duplicate_python_code,
)
from omnora.intelligence.health import (
    HealthFinding,
    ProjectHealthReport,
    build_project_health_report,
    project_health_to_dict,
)
from omnora.intelligence.inspector import InspectionReport, inspect_project
from omnora.intelligence.test_discovery import TestDiscoveryReport, TestFile, discover_python_tests\nfrom omnora.intelligence.test_results import (\n    TestResultReport,\n    parse_junit_report,\n    result_report_to_dict,\n    result_report_to_json,\n)\nfrom omnora.intelligence.maintainability import (
    MaintainabilityFinding,
    PythonAnalysisReport,
    analyze_python_project,
)

__all__ = [
    "DependencyGraphReport",\n    "ImportCycle",\n    "ModuleDependency",\n    "DuplicateCodeGroup",
    "DuplicateCodeReport",
    "DuplicateLocation",
    "HealthFinding",
    "InspectionReport",
    "MaintainabilityFinding",
    "ProjectHealthReport",
    "PythonAnalysisReport",\n    "TestDiscoveryReport",\n    "TestFile",\n    "TestResultReport",
    "analyze_python_project",\n    "analyze_python_imports",
    "build_project_health_report",
    "find_duplicate_python_code",
    "inspect_project",
    "project_health_to_dict",\n    "discover_python_tests",\n    "parse_junit_report",\n    "result_report_to_dict",\n    "result_report_to_json",
]
