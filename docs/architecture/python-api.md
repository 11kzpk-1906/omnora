# Python API and extension guidance

OMNORA is pre-alpha. The public Python API is intentionally small and exposed through
`omnora.intelligence`. Report objects are immutable dataclasses; their serializers
produce JSON-compatible dictionaries.

## Public entry points

| Capability | Public function |
|---|---|
| Source inventory | `inspect_project` |
| Python maintainability | `analyze_python_project` |
| Structural duplicate candidates | `find_duplicate_python_code` |
| Combined project health | `build_project_health_report` |
| SARIF export | `project_health_to_sarif` |
| Python test discovery | `discover_python_tests` |
| JUnit result ingestion | `parse_junit_report` |
| Python import graph | `analyze_python_imports` |
| Bug-prone pattern review | `analyze_python_patterns` |
| Project risk assessment | `assess_project_risk` |
| Risk report serialization | `risk_report_to_dict` |
| Ruff JSON ingestion | `parse_ruff_json_report` |
| Coverage XML ingestion | `parse_coverage_xml_report` |
| Workflow preview | `build_workflow_plan` |
| Local AI explanation (opt-in) | `OllamaExplainer` |

SQLite persistence is exposed through `omnora.core.Database`. Project history requires
an explicit `Database.initialize()` or the CLI command `omnora init`.

| Local store method | Purpose |
|---|---|
| `Database.list_activity_events` | List recent local activity events, optionally filtered by type |
| `Database.integrity_check` | Run SQLite integrity and foreign-key checks |
| `Database.backup` | Write a verified SQLite backup to an explicit destination |
| `Database.restore_backup` | Verify, migrate, and atomically restore a SQLite backup |
| `Database.prune_history` | Preview or apply explicit snapshot and activity retention rules |
| `Database.export_data` | Write a bounded JSON export of registrations, snapshots, and activity |
| `Database.import_data` | Validate and transactionally merge a JSON export, skipping duplicates |

Core report dataclasses (`ActivityEvent`, `IntegrityReport`, `BackupReport`,
`PruneReport`, `RestoreReport`, `ExportReport`, `ImportReport`, and
`RegisteredProject`) are exported from `omnora.core`.

## Behavioral guarantees

- Analysis functions require an explicit project path or report path.
- Source analysis parses files; it does not import or execute project modules.
- Parsers consume user-supplied report files and do not run the corresponding tools.
- Workflow plans are previews only. OMNORA never executes suggested shell commands.
- Recursive source scans accept configurable file-count, per-file byte, and aggregate-byte
  limits (the aggregate default is 50,000,000 bytes per analysis pass). Reads are bounded even
  if a file grows after its initial size check. The combined health report forwards this limit
  to each scanner.
- JUnit XML and coverage XML inputs are limited to 10 MB and reject DTD/entity declarations,
  including declarations encoded as UTF-16 or UTF-32. Ruff JSON is also size-bounded.
- Workflow manifests are limited to 1 MB. TOML configuration is limited to 1 MB and rejects
  unknown sections and keys.
- Saved SQLite snapshots must be JSON objects and are limited to 10 MB each. History reads
  are capped at 50 MB total per request. On POSIX systems, the database file is
  created/restricted to owner-only permissions.
- Local store activity records JSON-object metadata payloads. Backups write to a temporary
  file and pass SQLite integrity and foreign-key checks before replacing an explicit
  destination. JSON exports are capped at 50 MB; imports read at most 50 MB, validate all
  records before merging in one transaction, and skip existing records. Backup and export
  destinations must be explicit file paths that differ from the live database. Restores
  validate a bounded source copy before replacing the store and preserve the previous store
  by default. Retention pruning is preview-only unless explicitly applied; count-based
  keep rules and age cutoffs each mark matching records for removal.
- Findings are review prompts with evidence, not automatic proof of defects.
- Project risk assessment combines bounded source analysis with root-level
  `pyproject.toml` and `requirements*.txt` inspection. Manifests are capped at 1 MB
  and 20 files, `.env` contents are never read, and the advisory risk score is a
  documented weighted sum capped at 100 rather than proof of safety. No network
  vulnerability lookup is performed.
- Persistent snapshots stay in the local SQLite database.

## Optional native acceleration

The experimental `omnora_native` PyO3 extension is not a required dependency
and is not imported by the default installation unless it is available.
Python remains the reference implementation. The first accelerator handles
ASCII TODO/FIXME marker counting only; non-ASCII input falls back to Python so
Unicode uppercasing semantics remain unchanged.

Native changes must preserve the Python contract, remain optional across
supported platforms, and include equivalence tests plus repeatable benchmarks.
Do not port a scanner or analysis module to Rust solely because it appears
computationally intensive. Profile representative projects first and retain
the Python implementation as the correctness oracle.

## Compatibility and stability

Python 3.11+ is required. CI covers the supported Python versions listed in
`pyproject.toml`, enforces a minimum 95% test coverage floor, and builds and
smoke-tests both wheel and source distributions. The package includes a PEP 561
`py.typed` marker.

The project is pre-alpha, so public APIs may evolve before 1.0. New capabilities
should be added through exported functions and report dataclasses. Names beginning
with an underscore are implementation details and are not supported extension points.

## Adding an analysis module

1. Keep parsing deterministic and local.
2. Set explicit file-count, file-size, aggregate-byte, or report-size limits.
3. Return immutable report dataclasses with evidence and clear limitations.
4. Add focused tests for normal input, malformed input, and resource limits.
5. Export stable entry points from `omnora.intelligence`.
6. Document whether findings are heuristic, incomplete, or tool-reported.
