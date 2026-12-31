"""Bounded structural duplicate-code candidate detection for Python."""

from __future__ import annotations

import ast
import hashlib
import os
from collections import defaultdict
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
class DuplicateLocation:
    """A function candidate's source location."""

    path: Path
    line: int
    function: str


@dataclass(frozen=True, slots=True)
class DuplicateCodeGroup:
    """Functions with matching normalized AST structure."""

    fingerprint: str
    node_count: int
    locations: tuple[DuplicateLocation, ...]


@dataclass(frozen=True, slots=True)
class DuplicateCodeReport:
    """Summary of bounded Python duplicate-candidate analysis."""

    root: Path
    files_analyzed: int
    files_skipped: int
    syntax_errors: int
    functions_considered: int
    groups: tuple[DuplicateCodeGroup, ...]


class _NormalizeNamesAndLiterals(ast.NodeTransformer):
    """Normalize local identifiers and literal values for shape comparison."""

    def visit_Name(self, node: ast.Name) -> ast.AST:
        node.id = "_name"
        return node

    def visit_arg(self, node: ast.arg) -> ast.AST:
        node.arg = "_arg"
        node.annotation = self.visit(node.annotation) if node.annotation else None
        return node

    def visit_Constant(self, node: ast.Constant) -> ast.AST:
        value_type = type(node.value).__name__
        node.value = f"<{value_type}>"
        return node


def _function_fingerprint(node: ast.FunctionDef | ast.AsyncFunctionDef) -> tuple[str, int]:
    """Hash a normalized function body and return its AST node count."""
    body = list(node.body)
    if body and isinstance(body[0], ast.Expr) and isinstance(body[0].value, ast.Constant):
        if isinstance(body[0].value.value, str):
            body = body[1:]
    normalized = ast.Module(body=body, type_ignores=[])
    normalized = _NormalizeNamesAndLiterals().visit(normalized)
    ast.fix_missing_locations(normalized)
    node_count = sum(1 for _ in ast.walk(normalized))
    serialized = ast.dump(normalized, annotate_fields=True, include_attributes=False)
    digest = hashlib.sha256(serialized.encode("utf-8")).hexdigest()
    return digest, node_count


def find_duplicate_python_code(
    root: Path | str,
    *,
    max_files: int = MAX_FILES,
    max_file_bytes: int = MAX_FILE_BYTES,
    max_total_bytes: int = MAX_TOTAL_BYTES,
    min_ast_nodes: int = 12,
    max_groups: int = 200,
) -> DuplicateCodeReport:
    """Find structurally similar Python function bodies without executing code."""
    project = Path(root).expanduser()
    if not project.exists():
        raise FileNotFoundError(f"Project path does not exist: {project}")
    if not project.is_dir():
        raise NotADirectoryError(f"Project path is not a directory: {project}")
    if min(max_files, max_file_bytes, max_total_bytes, min_ast_nodes, max_groups) < 1:
        raise ValueError("Analysis limits must be positive integers.")

    candidates: dict[str, list[DuplicateLocation]] = defaultdict(list)
    sizes: dict[str, int] = {}
    analyzed = skipped = syntax_errors = functions_considered = 0
    total_bytes = 0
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
            examined += 1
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
            total_bytes += len(raw_source)
            try:
                source = raw_source.decode("utf-8")
            except UnicodeError:
                skipped += 1
                continue

            try:
                tree = ast.parse(source, filename=str(candidate))
            except SyntaxError:
                syntax_errors += 1
                skipped += 1
                continue

            analyzed += 1
            for node in ast.walk(tree):
                if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    continue
                functions_considered += 1
                fingerprint, node_count = _function_fingerprint(node)
                if node_count < min_ast_nodes:
                    continue
                candidates[fingerprint].append(
                    DuplicateLocation(candidate.relative_to(project), node.lineno, node.name)
                )
                sizes[fingerprint] = node_count

    groups = [
        DuplicateCodeGroup(
            fingerprint=key[:12],
            node_count=sizes[key],
            locations=tuple(sorted(locations, key=lambda item: (str(item.path), item.line))),
        )
        for key, locations in candidates.items()
        if len(locations) > 1
    ]
    groups.sort(key=lambda group: (-len(group.locations), -group.node_count, group.fingerprint))
    return DuplicateCodeReport(
        root=project.resolve(),
        files_analyzed=analyzed,
        files_skipped=skipped,
        syntax_errors=syntax_errors,
        functions_considered=functions_considered,
        groups=tuple(groups[:max_groups]),
    )
