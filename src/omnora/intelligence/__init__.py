"""Optional, local-first code intelligence capabilities."""

from omnora.intelligence.duplicates import (
    DuplicateCodeGroup,
    DuplicateCodeReport,
    DuplicateLocation,
    find_duplicate_python_code,
)
from omnora.intelligence.health import HealthRecommendation, ProjectHealthReport, analyze_project_health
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
    "HealthRecommendation",
    "InspectionReport",
    "ProjectHealthReport",
    "MaintainabilityFinding",
    "PythonAnalysisReport",
    "analyze_project_health",
    "analyze_python_project",
    "find_duplicate_python_code",
    "inspect_project",
]
