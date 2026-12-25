"""Optional, local-first code intelligence capabilities."""

from omnora.intelligence.duplicates import (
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
from omnora.intelligence.maintainability import (
    MaintainabilityFinding,
    PythonAnalysisReport,
    analyze_python_project,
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

__all__ = [
    "DuplicateCodeGroup",
    "DuplicateCodeReport",
    "DuplicateLocation",
    "HealthFinding",
    "InspectionReport",
    "MaintainabilityFinding",
    "ProjectHealthReport",
    "PythonAnalysisReport",
    "TestDiscoveryReport",
    "TestFile",
    "TestResultReport",
    "analyze_python_project",
    "build_project_health_report",
    "discover_python_tests",
    "find_duplicate_python_code",
    "inspect_project",
    "parse_junit_report",
    "project_health_to_dict",
    "result_report_to_dict",
    "result_report_to_json",
]
