# OMNORA

**Build better. Work smarter. Stay independent.**

OMNORA is an open-source, local-first engineering productivity toolkit for individual developers and technology teams. It aims to reduce avoidable engineering overhead through explainable, privacy-respecting developer intelligence.

> **Project stage:** Pre-alpha / early development. Features and limitations are documented explicitly; roadmap items are plans, not release guarantees.

## Documentation

Start with the [OMNORA Wiki](docs/wiki/Home.md).

| Guide | Description |
|---|---|
| [Getting Started](docs/wiki/Getting-Started.md) | Install OMNORA and run it locally |
| [Architecture](docs/wiki/Architecture.md) | Understand the core, persistence, API, and interfaces |
| [CLI Reference](docs/wiki/CLI-Reference.md) | Explore available CLI commands |
| [Intelligence](docs/wiki/Intelligence.md) | Learn about analysis and risk findings |
| [Desktop Application](docs/wiki/Desktop.md) | Set up and understand the desktop app |
| [Security & Privacy](docs/wiki/Security-and-Privacy.md) | Understand data handling and security boundaries |
| [Development Guide](docs/wiki/Development.md) | Contribute, test, and extend OMNORA |
| [Roadmap](docs/wiki/Roadmap.md) | Review current status and future priorities |

## Project at a glance

- **Python core:** CLI, bounded static analysis, diagnostics, and project intelligence.
- **SQLite:** opt-in local persistence, project registration, and health snapshots.
- **Desktop:** React + TypeScript frontend with a Tauri 2 native shell.
- **Local API:** optional FastAPI service for browser-based development and supported integrations.
- **Rust:** optional experimental native accelerators for source-inventory metrics; Python remains the portable reference.
- **Web dashboard:** separate Next.js foundation, still under development.

## Principles

- Local-first and useful offline.
- No mandatory account, telemetry, or cloud service.
- Explicit project paths; no automatic repository scanning.
- Read-only analysis by default.
- Bounded file counts, per-file sizes, aggregate scan bytes, and report sizes.
- Transparent findings instead of misleading quality scores.
- Cross-platform target: Windows, macOS, and Linux.

## Getting started

Requirements: Python 3.11 or newer. CI validates Python 3.11–3.14.

```bash
git clone https://github.com/11kzpk-1906/omnora.git
cd omnora
python -m venv .venv

# Windows PowerShell
.venv\Scripts\Activate.ps1

# macOS / Linux
source .venv/bin/activate

python -m pip install -e ".[dev]"
omnora --help
omnora version
omnora doctor
```

Initialize OMNORA's local SQLite store only when needed:

```bash
omnora init
```

## Configuration and local data

OMNORA reads an optional `config.toml` from the platform's user configuration
directory. Supported settings are `general.log_level`,
`storage.database_path`, and `workspaces.paths`. Configuration files are
limited to 1 MB, and unknown sections or keys are rejected rather than silently
ignored.

The local SQLite database is created only by explicit initialization or
write commands. On POSIX systems, OMNORA creates/restricts the database file
to owner-only permissions. Saved project snapshots must be JSON objects and
are limited to 10 MB each. History reads are capped at 50 MB total per request.
Schema upgrades are applied only by `omnora init`; the current schema version is 4.

## Source inventory

```bash
omnora inspect ./path/to/project
```

Reports supported source-file counts, lines, blank lines, TODO/FIXME markers, and extension counts. Skips common generated/vendor folders and symlinks.

## Optional Rust accelerator (experimental)

The default installation remains Python-only. The optional PyO3 extension in
`crates/omnora-native/` accelerates two ASCII byte-processing operations used by
source inventory: combined line/blank-line/TODO/FIXME summaries and standalone
TODO/FIXME marker counting. Non-ASCII source always uses the Python reference
implementation, preserving Unicode semantics. No Rust compiler or native
binary is required to use OMNORA, and `omnora doctor` reports whether the
extension is active.

Build and install the accelerator from the repository root:

```bash
python -m pip install maturin
cd crates/omnora-native
maturin develop --release
cd ../..
```

Run the informational comparison benchmarks:

```bash
python benchmarks/benchmark_native_markers.py --size-mib 8 --iterations 15
python benchmarks/benchmark_native_source.py --size-mib 8 --iterations 15
```

The benchmarks verify identical results before reporting timings. Results are
machine-dependent and are not used as a pass/fail performance threshold.
The extension remains optional; Python is the portable reference and fallback.
See [`crates/omnora-native/README.md`](crates/omnora-native/README.md) for the
native contract and CI commands.

## Python maintainability analysis

```bash
omnora analyze-python ./path/to/project
```

Uses Python AST to report classes, functions, long functions, branch-heavy functions, and functions with many parameters. Complexity is a lightweight branch-count estimate, not a formal quality score.

## Python duplicate-code candidates

```bash
omnora find-duplicates ./path/to/project
```

Compares normalized function-body structures. Similarity groups are review candidates, not proof of identical behavior.

## Combined project health report

```bash
omnora health ./path/to/project
omnora health ./path/to/project --format json
```

Combines inventory, Python structure, maintainability signals, duplicate candidates, TODO/FIXME markers, and coverage warnings. Findings include evidence and suggested next steps; OMNORA intentionally avoids a single-number code-quality score.

Export the combined health report in SARIF 2.1.0 for compatible code-scanning and review tools:

```bash
omnora health ./path/to/project --format sarif
```

SARIF results preserve rule IDs, evidence locations when available, severity, and review recommendations. OMNORA reports are advisory; SARIF warning levels are not automatic defect verdicts.


## Python bug-prone pattern review

```bash
omnora review-patterns ./path/to/project
omnora review-patterns ./path/to/project --format json
```

Checks for a small set of explainable patterns: mutable default arguments, broad or bare exception handlers, silently discarded exceptions, dynamic `eval`/`exec` calls, and runtime assertions in non-test code. Findings are review prompts, not proof of vulnerabilities or defects. The scanner is static, bounded, and never imports or executes project modules.


## Python import and dependency graph

```bash
omnora dependency-graph ./path/to/project
omnora dependency-graph ./path/to/project --format json
```

Builds a static graph of resolvable local Python imports, reports module fan-in/fan-out, and highlights strongly connected import cycles. It does not import modules or execute project code. Dynamic imports and dependencies outside the selected project cannot be resolved reliably and are not represented as local edges.


## Project risk assessment

```bash
omnora assess-risk ./path/to/project
omnora assess-risk ./path/to/project --format json
```

Combines bounded source analysis with root-level dependency and configuration
checks into explainable risk findings, actionable recommendations, and a
transparent review-priority score. It currently covers unpinned or wildcard
dependencies, insecure HTTP package sources, invalid or unreadable manifests,
a root `.env` file that is not ignored by `.gitignore` (contents are never
read), local import cycles, risky Python patterns, maintainability signals,
missing Python tests, and incomplete analysis coverage. No network
vulnerability lookup is performed, and the score is not a safety guarantee.


## Python test intelligence

Discover pytest/unittest-style test files and definitions without importing modules or executing tests:

```bash
omnora discover-tests ./path/to/project
```

Summarize an existing JUnit XML report generated by your test runner:

```bash
omnora test-results ./artifacts/junit.xml
omnora test-results ./artifacts/junit.xml --format json
```

The parser is local and size-bounded (10 MB), rejects DTD/entity declarations
including UTF-16/UTF-32 encoded declarations, and reports
pass/failure/error/skipped counts and duration. OMNORA does not run tests
automatically.

## Optional local AI explanations

If Ollama is running locally, OMNORA can explain aggregate health metrics:

```bash
omnora explain-health ./path/to/project --model qwen3.5:2b
```

The command is opt-in and requires an explicit model name. It accepts only literal loopback IPs (127.0.0.1 or ::1), rejects redirects, and sends aggregate counts only—no source code, file paths, credentials, or repository contents. It does not use a cloud provider. Model output is advisory and may be inaccurate.


## Preview-only workflow plans

```bash
omnora plan-checks ./path/to/project
omnora plan-checks ./path/to/project --format json
```

OMNORA reads root-level project manifests and suggests common test, lint, type-check, and build commands. It never executes them. Review every suggested command and run only the checks you want.


## Local lint and coverage report ingestion

Parse existing reports produced by your own tools:

```bash
omnora lint-results ./artifacts/ruff.json
omnora lint-results ./artifacts/ruff.json --format json
omnora coverage-results ./artifacts/coverage.xml
omnora coverage-results ./artifacts/coverage.xml --format json
```

Ruff JSON and Cobertura/coverage.py XML are read locally with 10 MB input-size
limits. XML ingestion rejects DTD/entity declarations across common Unicode
encodings. OMNORA summarizes diagnostics and coverage totals; it does not run
linters or tests and does not modify source files.


## Local project history

Initialize the local SQLite store (this also upgrades older schemas):

```bash
omnora init
```

Save a point-in-time report and inspect its history:

```bash
omnora snapshot ./path/to/project
omnora history ./path/to/project
omnora history ./path/to/project --limit 30
```

Snapshots are stored locally in SQLite and include the report JSON. OMNORA does not upload project data. History compares raw metric changes between snapshots; it does not present them as an automatic quality score.


## Registered local projects

Register project directories in OMNORA's local SQLite database:

```bash
omnora init
omnora register-project ./path/to/project
omnora register-project ./another/project --name "Display name"
omnora list-projects
omnora unregister-project 1
```

Registration stores only a display name, canonical directory path, and creation timestamp. It does not scan, import, execute, modify, or upload project files. Unregistering removes only OMNORA's registration metadata; the project directory and its contents remain untouched. Duplicate canonical paths are rejected.


## Local store maintenance

Inspect and maintain the local SQLite store with explicit destination paths:

```bash
omnora integrity
omnora integrity --format json
omnora activity --limit 20
omnora activity --type snapshot.saved --format json
omnora backup ./backups/omnora.sqlite3
omnora export-data ./backups/omnora-export.json
omnora import-data ./backups/omnora-export.json
```

`integrity` runs SQLite integrity and foreign-key checks and exits non-zero when issues are reported. `backup` creates a verified SQLite copy and requires `--overwrite` to replace an existing file. `export-data` writes a bounded (50 MB) JSON bundle containing registrations, snapshots, and activity; review exports before sharing because they include local paths and report contents. `import-data` validates a bundle before merging it in a transaction and skips records that already exist. `activity` shows recent local events such as registrations, snapshots, backups, exports, and imports. None of these commands uses the network.


## Desktop application

The React + TypeScript application in [`desktop/`](desktop/) provides the
local project dashboard, diagnostics, and API connection status. It supports
light, dark, and system themes. The native shell uses Tauri 2; the Python
package remains the source of truth for analysis and persistence.

Install the API extra and start the local API from the repository root:

```bash
python -m pip install -e ".[api]"
python -m uvicorn omnora.api.app:app --host 127.0.0.1 --port 8000
```

Then start the frontend (Node.js 22+, pnpm 10):

```bash
cd desktop
corepack enable && corepack prepare pnpm@10 --activate
pnpm install
pnpm dev
```

The Vite dev server runs at <http://127.0.0.1:5173> and proxies `/api`
requests to the local Python API on port 8000.

For the current native development scaffold, run the frontend and Tauri host
in separate terminals. In the second terminal, run:

```bash
pnpm native:run
```

The Tauri shell is not yet a self-contained distributable; managed Python
sidecar lifecycle and installer bundling remain follow-up work. See
[`desktop/README.md`](desktop/README.md) for prerequisites, scripts,
architecture, and security details.

## Current capabilities

- Python package and CLI.
- Cross-platform configuration and data paths.
- Strict, 1 MB-bounded TOML configuration and configurable logging.
- Private POSIX SQLite database-file permissions and bounded JSON-object snapshots.
- Shared bounded binary reads for source files, manifests, and local tool reports.
- Local SQLite storage with explicit initialization, schema migration, project registration, and project-health snapshot history.
- Local store maintenance with activity history, integrity checks, verified SQLite backups, and bounded JSON export/import.
- Typed in-process event bus, diagnostics, and metadata-only module registry.
- Bounded source-tree inventory across common language extensions, with optional Rust acceleration for ASCII source summaries and marker counts.
- Python AST maintainability analysis and structural duplicate candidates.
- Combined text/JSON/SARIF project health reports.
- Static Python test discovery and bounded JUnit XML ingestion.
- Local Ruff JSON and coverage XML report ingestion.
- Static local Python import graph and cycle detection.
- Conservative Python bug-prone pattern review, integrated into project health reports.
- Explainable project risk assessment with transparent scoring and recommendations across dependency manifests, configuration exposure, import cycles, code patterns, test gaps, and analysis coverage.
- Local Ruff/coverage ingestion, preview-only workflow plans, and optional loopback-only AI explanations.
- Optional local FastAPI service (`omnora.api`, via the `api` extra) with read-only health and dashboard status endpoints, plus a React/TypeScript desktop dashboard in `desktop/` with light/dark/system themes.
- Automated tests and GitHub Actions quality checks.

## Python-first roadmap

The Python core is implemented and validated at the current pre-alpha scope.
It includes the local CLI, configuration and SQLite foundation, documented
intelligence APIs, bounded static analysis and report ingestion, preview-only
workflow planning, optional loopback-only explanations, and the read-only
local API used by the desktop dashboard.

The Python core release checks cover Python 3.11–3.14, Linux, Windows, and
macOS. CI enforces a 95% coverage floor and builds and smoke-tests both wheel
and source distributions. This marks the end of the Python-first foundation
phase, not a 1.0 stability guarantee.

Rust will be considered only for measured performance bottlenecks behind
narrow optional interfaces. Python remains the portable reference
implementation.

## Optional web dashboard

A separate Next.js application is being developed in
[`omnora-dashboard/`](omnora-dashboard/). It is an early foundation and is
not required for the Python CLI or desktop application.

To run its development server:

```bash
cd omnora-dashboard
pnpm install
pnpm dev
```

The dashboard is under active development; do not assume that all desktop or
core capabilities are available through the web interface.

## Rust optimization stage

The experimental native scope is intentionally narrow: optional Rust
accelerators for ASCII source summaries (lines, blank lines, TODO/FIXME
markers) and marker counting behind the existing Python inspector. The
extension exposes a versioned API and stays optional; it does not replace
directory walking, file limits, decoding, AST analysis, or any public Python
API. Python remains the correctness oracle and handles all non-ASCII input.

Native changes are validated by Rust unit tests, Python parity/fallback tests,
and cross-platform CI on Linux, Windows, and macOS. The informational
benchmarks provide reproducible evidence before additional hot paths are
considered. Broader Rust work requires the same benchmark evidence and
equivalent correctness tests before it can be adopted.

## Privacy and safety

- No mandatory network connection, account, or telemetry.
- No source execution, modification, or upload during analysis.
- No automatic scans; the user supplies the project path.
- Symlinks and common generated/vendor directories are skipped.
- File-count, per-file, aggregate, and report-size limits protect resources.
- Future automation and integrations must be opt-in and permission-scoped.

## Contributing

Read [CONTRIBUTING.md](CONTRIBUTING.md) before contributing. Report security concerns using [SECURITY.md](SECURITY.md).

## License

OMNORA is licensed under the [Apache License 2.0](LICENSE).


## Optional Sentry monitoring

OMNORA remains local-first and sends no telemetry by default. To opt in to error
reporting and performance monitoring, install the optional integration:

```bash
python -m pip install -e ".[monitoring]"
```

Set `SENTRY_DSN` in the environment before starting OMNORA. The DSN is read
from the environment and is not stored in the repository or OMNORA's config
file. Without `SENTRY_DSN`, the Sentry SDK is not imported and no network
requests are made.

Optional sampling controls accept values from `0.0` to `1.0`:

- `OMNORA_SENTRY_TRACES_SAMPLE_RATE` (default: `0.0`)
- `OMNORA_SENTRY_PROFILE_SESSION_SAMPLE_RATE` (default: `0.0`)
- `OMNORA_ENVIRONMENT` (default: `development`)

Personal data collection is disabled by default. Choose sampling rates
deliberately; higher rates send more performance data.
