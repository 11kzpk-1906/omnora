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

__all__ = [
    "DuplicateCodeGroup",
    "DuplicateCodeReport",
    "DuplicateLocation",
    "HealthFinding",
    "InspectionReport",
    "MaintainabilityFinding",
    "ProjectHealthReport",
    "PythonAnalysisReport",
    "analyze_python_project",
    "build_project_health_report",
    "find_duplicate_python_code",
    "inspect_project",
    "project_health_to_dict",
]
