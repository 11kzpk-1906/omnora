# OMNORA architecture overview

## Design goals

OMNORA is a local-first, modular engineering productivity toolkit. The Python package and CLI are the first interface. Desktop and optional self-hosted web interfaces will consume stable core APIs.

## Implemented foundation

- `core.config`: strict, size-bounded TOML settings and cross-platform user directories.
- `core.logging`: configurable standard-library logging.
- `core.database`: explicit SQLite initialization, schema migrations (current
  schema v4), owner-only POSIX database-file permissions, bounded JSON snapshot
  storage, activity events, integrity/foreign-key checks, verified local
  backups, and bounded JSON export/import with duplicate-aware merging.
- `core.events`: typed synchronous in-process event dispatch.
- `core.diagnostics`: structured, read-only runtime checks.
- `core.registry`: metadata-only module registration and API compatibility checks.
- `intelligence.inspector`: explicit-path source inventory with strict size/count bounds, no execution, and no network access. An optional PyO3 extension (`crates/omnora-native/`) accelerates ASCII line/blank-line/marker summaries; the Python implementation remains the reference and fallback.
- `intelligence.risk`: bounded project risk assessment combining dependency manifests, configuration exposure checks, source patterns, import cycles, test gaps, and analysis coverage into advisory findings with a transparent score.
- Shared bounded binary reads for project source, manifests, and user-supplied reports; XML report ingestion rejects DTD/entity declarations.

## Code inspection contract

The inspector is deliberately conservative: it analyzes only supported text-source extensions, skips symlinks and common generated/vendor folders, and has configurable internal safety limits. It reports aggregate counts only. It does not execute project code, install dependencies, alter files, or upload content. Optional native acceleration applies only to ASCII byte summaries; Python preserves Unicode semantics and regression behavior. More advanced analysis should be introduced as separate, explainable checks with user-visible scope.

## Extension security boundary

The current registry stores metadata only. It does not import, execute, discover, or install third-party code. A future extension system requires a separate threat model, explicit permissions, user consent, and compatibility guarantees before any code-loading mechanism is introduced.

## Privacy and execution model

- Core commands work offline.
- No telemetry or background network activity.
- Project access is scoped to paths explicitly supplied by the user.
- Diagnostics avoid collecting secrets, file contents, or source code.
- Persistent storage is local and is created only through an explicit command.

## Evolution

New modules depend on documented core interfaces rather than reaching into one another's internals. Avoid background services and heavyweight dependencies until a demonstrated use case requires them.
