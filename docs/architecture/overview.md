# OMNORA architecture overview

## Design goals

OMNORA is a local-first, modular engineering productivity toolkit. The Python package and CLI are the first interface. Desktop and optional self-hosted web interfaces will consume stable core APIs.

## Implemented foundation

- `core.config`: validated TOML settings and cross-platform user directories.
- `core.logging`: configurable standard-library logging.
- `core.database`: explicit SQLite initialization and schema version metadata.
- `core.events`: typed synchronous in-process event dispatch.
- `core.diagnostics`: structured, read-only runtime checks.
- `core.registry`: metadata-only module registration and API compatibility checks.

## Seven foundation steps

1. Establish package metadata, CLI entry point, CI, and contributor guidance.
2. Add validated configuration with safe defaults.
3. Add configurable logging with predictable output.
4. Add versioned local SQLite persistence.
5. Add a typed in-process event bus.
6. Add explainable diagnostics and module API contracts.
7. Integrate the foundation into the CLI and cover it with tests and documentation.

## Extension security boundary

The current registry stores metadata only. It does not import, execute, discover, or install third-party code. A future extension system requires a separate threat model, explicit permissions, user consent, and compatibility guarantees before any code-loading mechanism is introduced.

## Privacy and execution model

- Core commands work offline.
- No telemetry or background network activity.
- Project access is scoped to paths explicitly supplied by the user.
- Diagnostics should avoid collecting secrets, file contents, or source code.
- Persistent storage is local and is created only through an explicit command.

## Evolution

New modules depend on documented core interfaces rather than reaching into one another's internals. Avoid background services and heavyweight dependencies until a demonstrated use case requires them.
