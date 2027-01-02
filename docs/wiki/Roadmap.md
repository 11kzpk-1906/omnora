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

Further work may include retention policies and dedicated restore workflows.

### Desktop - active development

- React + TypeScript frontend.
- Tauri 2 native host with platform application icons.
- Project and diagnostics UI foundations with working Overview, Projects,
  Diagnostics, and Settings views.
- Explicit local-storage initialization onboarding.
- Project registration and read-only project inspection through the managed
  Python sidecar bridge.
- Theme preferences.
- Python process/IPC bridge with bounded requests, response timeout, crash recovery for read-only calls, and graceful shutdown.
- Three-OS native CI covering bridge protocol tests, Rust formatting, Clippy, and sidecar tests.

Before calling the desktop production-ready, validate the remaining end-to-end project workflows and package native builds on Windows, macOS, and Linux.

### Rust - experimental stage implemented

- Optional versioned PyO3 extension.
- ASCII source-inventory accelerator for lines, blank lines, and TODO/FIXME markers.
- ASCII standalone marker-counting accelerator.
- Python reference fallback for Unicode and when the extension is unavailable.
- Diagnostics status reporting (`Native acceleration`).
- Correctness/parity tests, informational benchmarks, and Linux/Windows/macOS Rust CI.
- Profile representative workloads before extending native coverage to other hot paths.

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
- Experimental source-metrics stage is implemented and benchmarked.
- Continue profiling real workloads before adding further native hot paths.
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
