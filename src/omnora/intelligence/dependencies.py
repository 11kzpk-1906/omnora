"""Static local Python import graph and cycle analysis."""

from __future__ import annotations

import ast
import os
from dataclasses import dataclass
from pathlib import Path

from omnora.intelligence._bounded_files import (
    IGNORED_DIRECTORIES,
    MAX_FILE_BYTES,
    MAX_FILES,
    MAX_TOTAL_BYTES,
    FileLimitExceeded,
    read_bounded_bytes,
)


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



def analyze_python_imports(
    root: Path | str,
    *,
    max_files: int = MAX_FILES,
    max_file_bytes: int = MAX_FILE_BYTES,
    max_total_bytes: int = MAX_TOTAL_BYTES,
) -> DependencyGraphReport:
    """Build a local import graph from Python syntax trees without importing code."""
    project = Path(root).expanduser()
    if not project.exists():
        raise FileNotFoundError(f"Project path does not exist: {project}")
    if not project.is_dir():
        raise NotADirectoryError(f"Project path is not a directory: {project}")
    if min(max_files, max_file_bytes, max_total_bytes) < 1:
        raise ValueError("Analysis limits must be positive integers.")

    sources: dict[str, tuple[Path, ast.Module, bool]] = {}
    skipped = syntax_errors = total_bytes = 0
    examined = 0

    for directory, dirnames, filenames in os.walk(project, followlinks=False):
        current = Path(directory)
        dirnames[:] = sorted(
            name for name in dirnames
            if name not in IGNORED_DIRECTORIES and not (current / name).is_symlink()
        )
        for filename in sorted(filenames):
            candidate = current / filename
            if candidate.is_symlink() or candidate.suffix.lower() not in {".py", ".pyi"}:
                continue
            if examined >= max_files:
                skipped += 1
                continue
            remaining_bytes = max_total_bytes - total_bytes
            read_limit = min(max_file_bytes, remaining_bytes)
            if read_limit < 1:
                skipped += 1
                continue
            try:
                raw_source = read_bounded_bytes(candidate, max_bytes=read_limit)
            except (OSError, FileLimitExceeded):
                skipped += 1
                continue
            try:
                source = raw_source.decode("utf-8")
            except UnicodeError:
                skipped += 1
                continue

            examined += 1
            total_bytes += len(raw_source)
            try:
                tree = ast.parse(source, filename=str(candidate))
            except SyntaxError:
                syntax_errors += 1
                skipped += 1
                continue

            relative = candidate.relative_to(project)
            name = _module_name(candidate, relative)
            if not name or name in sources:
                skipped += 1
                continue
            sources[name] = (relative, tree, candidate.name == "__init__.py")

    known_modules = set(sources)
    graph: dict[str, set[str]] = {}
    external_imports = 0
    for name, (_, tree, is_package) in sources.items():
        dependencies, external = _resolve_imports(
            tree, name, is_package, known_modules
        )
        graph[name] = dependencies
        external_imports += external

    dependents: dict[str, set[str]] = {name: set() for name in graph}
    for module, dependencies in graph.items():
        for dependency in dependencies:
            dependents[dependency].add(module)

    modules = tuple(
        ModuleDependency(
            name=name,
            path=sources[name][0],
            dependencies=tuple(sorted(graph[name])),
            dependents=tuple(sorted(dependents[name])),
        )
        for name in sorted(graph)
    )
    cycles = _find_cycles(graph)
    return DependencyGraphReport(
        root=project.resolve(),
        modules_analyzed=len(modules),
        edges=sum(len(items) for items in graph.values()),
        files_skipped=skipped,
        syntax_errors=syntax_errors,
        external_imports=external_imports,
        modules=modules,
        cycles=cycles,
    )
