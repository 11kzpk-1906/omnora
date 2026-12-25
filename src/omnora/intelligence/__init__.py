"""Optional, local-first code intelligence capabilities."""

from omnora.intelligence.inspector import InspectionReport, inspect_project
from omnora.intelligence.maintainability import (
    MaintainabilityFinding,
    PythonAnalysisReport,
    analyze_python_project,
)

__all__ = [
    "InspectionReport",
    "MaintainabilityFinding",
    "PythonAnalysisReport",
    "analyze_python_project",
    "inspect_project",
]
