# Changelog

All notable changes to OMNORA are documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

OMNORA is pre-alpha; APIs may change between releases.

## [Unreleased]

### Added

- Python package and CLI (`omnora`) with cross-platform configuration and
  data paths on Windows, macOS, and Linux.
- Validated TOML configuration and configurable logging.
- Local SQLite store with explicit initialization, schema migration,
  project registration, and project-health snapshot history.
- Local store maintenance: schema v4 activity-event index and history
  (`omnora activity`), SQLite integrity/foreign-key checks (`omnora integrity`),
  verified local backups (`omnora backup`), and bounded JSON export/import
  (`omnora export-data`, `omnora import-data`) with transactional duplicate-aware
  merging and explicit destination paths.
- Local store lifecycle: previewable retention pruning (`omnora prune`) with
  per-project snapshot keep limits, activity keep limits, and age cutoffs; and
  verified restore workflows (`omnora restore-backup`) that migrate older
  backups and preserve the previous store in a timestamped pre-restore copy by
  default.
- Typed in-process event bus, diagnostics, and metadata-only module registry.
- Bounded, read-only source-tree inventory across common language extensions.
- Python AST maintainability analysis and structural duplicate-code candidates.
- Combined project health reports in text, JSON, and SARIF 2.1.0 formats.
- Static Python test discovery and bounded JUnit XML ingestion.
- Local Ruff JSON and coverage XML report ingestion.
- Static local Python import graph with cycle detection.
- Conservative Python bug-prone pattern review, integrated into health reports.
- Explainable project risk assessment (`omnora assess-risk`, `assess_project_risk`)
  covering dependency manifest risks, configuration exposure, import cycles,
  source patterns, test gaps, and analysis coverage with a transparent advisory score.
- Preview-only workflow plans derived from project manifests (never executed).
- Optional loopback-only Ollama explanations of aggregate health metrics.
- Optional local FastAPI service (`omnora.api`) with read-only health and
  dashboard status endpoints.
- Optional Sentry monitoring, disabled unless `SENTRY_DSN` is configured.

### Fixed

- CI now installs the development tools it runs (the `dev` extra is a real
  pip extra; the fuller local tool set remains a uv dependency-group).
- Workflow cache poisoning: pull-request jobs run in a separate workflow
  without any cache; only trusted `push`/`workflow_dispatch` runs use it.
