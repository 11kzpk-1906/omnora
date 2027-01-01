# Architecture

## Design overview

OMNORA is organized around a portable Python core. Other interfaces and accelerators are optional layers around that core.

```text
                  OMNORA
                    |
          +---------+----------+
          |                    |
       CLI (Typer)        Desktop UI
          |               React + TS
          |                    |
          |                Tauri 2
          |                    |
          +------ Local API / Bridge
                    |
                Python Core
                    |
       +------------+-------------+
       |            |             |
    Analysis     Persistence   Diagnostics
       |            |             |
       +------------+-------------+
                    |
             SQLite (optional
              explicit setup)
                    |
       Optional local AI / Ollama

       Optional Rust / PyO3 accelerator
```

This is a conceptual view, not a promise that every component is enabled in every installation.

## Python core

The Python package lives in `src/omnora/`. It owns the primary application logic, CLI, diagnostics, project analysis, and local data workflows.

Key areas include:

- `cli.py` — Typer command-line interface.
- `core/` — shared application foundations.
- `intelligence/` — source and project analysis.
- `api/` — optional local HTTP API.
- `desktop_bridge.py` — desktop-facing process/bridge integration.

Python is the reference implementation. Native code must remain optional and preserve equivalent behavior.

## Persistence

OMNORA uses SQLite for explicit local persistence (current schema version 4), including project registrations, health snapshots, and local activity events. Database initialization is an explicit user action. The store also supports integrity checks, verified local backups, and bounded JSON export/import with duplicate-aware merging. The database is not a cloud service and is not automatically synchronized.

## API and desktop integration

The optional FastAPI service exposes local endpoints for desktop/dashboard integration. The desktop project lives in `desktop/` and uses React + TypeScript with Tauri 2 for its native host.

The desktop bridge communicates with a persistent Python process using a bounded JSON-lines protocol and Tauri IPC. Treat this interface as an evolving internal contract until it is explicitly versioned.

## Optional Rust accelerator (experimental)

The native extension lives in `crates/omnora-native/` and uses PyO3. It accelerates two ASCII byte-processing operations used by source inventory: combined line/blank-line/TODO/FIXME summaries and standalone TODO/FIXME marker counts. Non-ASCII input uses Python to preserve Unicode line-breaking, whitespace, and uppercasing semantics. The extension exposes `API_VERSION` and `__version__`, and `omnora doctor` reports whether acceleration is active.

Python remains the portable fallback and reference behavior. Rust unit tests, Python parity/fallback tests, cross-platform CI, and informational benchmarks guard the contract. Build instructions and benchmark notes are in the root README and [`crates/omnora-native/README.md`](../../crates/omnora-native/README.md).

## Dependency philosophy

- Keep the basic CLI dependency footprint small.
- Put optional capabilities behind extras.
- Do not require Rust to install or use the Python core.
- Do not require cloud services for local workflows.
- Avoid duplicating business logic across Python, Rust, and the frontend.
