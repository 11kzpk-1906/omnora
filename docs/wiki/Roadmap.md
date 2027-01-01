# Roadmap

This roadmap separates the current repository state from future direction. It is a planning document, not a release commitment.

## Current foundation

### Python core — substantially implemented

- Python package and Typer CLI.
- Cross-platform configuration and data paths.
- Logging, diagnostics, and in-process event infrastructure.
- Source inventory and Python static analysis.
- Project health and risk reports.
- Test discovery and report ingestion.
- Preview-only check plans.
- Local SQLite project registration and snapshot history.
- Optional local API and Ollama-based aggregate explanations.

### Persistence - implemented foundation

- Explicit SQLite initialization.
- Schema migration support (current schema version 4).
- Project metadata and health snapshot history.
- Activity history, integrity checks, verified backups, and bounded JSON export/import.
- Previewable retention pruning and verified restore workflows with automatic pre-restore preservation.

### Desktop — active development

- React + TypeScript frontend.
- Tauri 2 native host.
- Project and diagnostics UI foundations.
- Theme preferences.
- Python process/IPC bridge.

Before calling the desktop production-ready, validate end-to-end integration and native builds on Windows, macOS, and Linux.

### Rust — experimental

- Optional PyO3 extension.
- Narrow source-inventory marker-counting accelerator.
- Python fallback and correctness comparison.
- Informational benchmark.

Rust is not a replacement for the Python core.

## Next milestones

### 1. Stabilize desktop foundation
- Fix platform packaging prerequisites and assets.
- Keep native CI green across supported platforms.
- Verify Python sidecar lifecycle and IPC error handling.
- Validate project registration, diagnostics, and analysis end-to-end.

### 2. Strengthen engineering intelligence
- Improve explainability and evidence quality.
- Expand supported project and language signals carefully.
- Improve historical comparisons and trend reporting.
- Make analysis coverage and limitations visible.

### 3. Build automation safely
- Introduce an explicit task/workflow model.
- Add preview/dry-run behavior and execution history.
- Require user approval for actions that modify projects or run commands.
- Keep permissions narrow and auditable.

### 4. Plugin architecture
- Define a versioned plugin manifest and SDK.
- Specify lifecycle, compatibility, and permissions.
- Isolate untrusted plugins and make capabilities opt-in.
- Document a stable extension contract before encouraging third-party plugins.

### 5. Measured native optimization
- Profile real workloads first.
- Optimize only proven bottlenecks.
- Preserve Python fallback and behavioral parity.
- Publish reproducible benchmarks.

### 6. Optional web dashboard
- Consider only after desktop and local workflows are stable.
- Keep remote access and synchronization optional.
- Define authentication and threat models before exposing project data remotely.

### 7. Production readiness
- Cross-platform packaging and installation.
- Upgrade and recovery behavior.
- Security and dependency audits.
- Documentation, release notes, checksums, and support policy.

## Guiding development order

Python core → SQLite persistence → React + TypeScript desktop → targeted Rust optimization → optional web dashboard.

The repository already contains foundations in several later stages. The sequence above describes the intended priority for completing and stabilizing them, not a claim that those components do not exist yet.
