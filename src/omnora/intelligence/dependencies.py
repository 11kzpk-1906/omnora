"""Static local Python import graph and cycle analysis."""

from __future__ import annotations

import ast
import os
from dataclasses import dataclass
from pathlib import Path

from omnora.intelligence.inspector import IGNORED_DIRECTORIES, MAX_FILE_BYTES, MAX_FILES

MAX_TOTAL_BYTES = 50_000_000


@dataclass(frozen=True, slots=True)
class ModuleDependency:
    """One discovered module and its direct local dependency relationships."""

    name: str
    path: Path
    dependencies: tuple[str, ...]
    dependents: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class ImportCycle:
    """A strongly connected group of modules that depend on one another."""

    modules: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class DependencyGraphReport:
    """Bounded, static import graph for Python files in an explicit project."""

    root: Path
    modules_analyzed: int
    edges: int
    files_skipped: int
    syntax_errors: int
    external_imports: int
    modules: tuple[ModuleDependency, ...]
    cycles: tuple[ImportCycle, ...]


def _module_name(path: Path, relative: Path) -> str:
    """Derive a stable module name, starting at the first package directory."""
    parts = list(relative.with_suffix("").parts)
    if parts and parts[-1] == "__init__":
        parts.pop()
    package_start = next(
        (
            index
            for index, part in enumerate(relative.parts[:-1])
            if (path.parents[len(relative.parts) - index - 2] / "__init__.py").is_file()
        ),
        None,
    )
    if package_start is not None:
        parts = parts[package_start:]
    return ".".join(parts)


def _resolve_imports(
    tree: ast.Module,
    module_name: str,
    is_package: bool,
    known_modules: set[str],
) -> tuple[set[str], int]:
    """Resolve imports that map to scanned local modules; count external imports."""
    dependencies: set[str] = set()
    external = 0
    package = module_name if is_package else module_name.rpartition(".")[0]

    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                if alias.name in known_modules:
                    dependencies.add(alias.name)
                else:
                    external += 1
        elif isinstance(node, ast.ImportFrom):
            if node.level:
                package_parts = package.split(".") if package else []
                keep = len(package_parts) - node.level + 1
                if keep < 0:
                    external += 1
                    continue
                base_parts = package_parts[:keep]
                if node.module:
                    base_parts.extend(node.module.split("."))
                base = ".".join(base_parts)
            else:
                base = node.module or ""

            candidates: set[str] = set()
            if base:
                if base in known_modules:
                    candidates.add(base)
                for alias in node.names:
                    child = f"{base}.{alias.name}"
                    if child in known_modules:
                        candidates.add(child)
            if candidates:
                dependencies.update(candidates)
            else:
                external += 1

    return dependencies, external


def _find_cycles(graph: dict[str, set[str]]) -> tuple[ImportCycle, ...]:
    """Find strongly connected components iteratively to avoid recursion limits."""
    reverse: dict[str, set[str]] = {name: set() for name in graph}
    for module, dependencies in graph.items():
        for dependency in dependencies:
            reverse[dependency].add(module)

    visited: set[str] = set()
    finish_order: list[str] = []
    for start in sorted(graph):
        if start in visited:
            continue
        stack: list[tuple[str, bool]] = [(start, False)]
        while stack:
            module, expanded = stack.pop()
            if expanded:
                finish_order.append(module)
                continue
            if module in visited:
                continue
            visited.add(module)
            stack.append((module, True))
            for dependency in sorted(graph[module], reverse=True):
                if dependency not in visited:
                    stack.append((dependency, False))

    visited.clear()
    components: list[ImportCycle] = []
    for start in reversed(finish_order):
        if start in visited:
            continue
        component: list[str] = []
        pending = [start]
        visited.add(start)
        while pending:
            module = pending.pop()
            component.append(module)
            for dependent in sorted(reverse[module], reverse=True):
                if dependent not in visited:
                    visited.add(dependent)
                    pending.append(dependent)
        if len(component) > 1 or start in graph[start]:
            components.append(ImportCycle(tuple(sorted(component))))

    return tuple(sorted(components, key=lambda item: item.modules))

