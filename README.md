# OMNORA

**Build better. Work smarter. Stay independent.**

OMNORA is an open-source, local-first engineering productivity toolkit for individual developers and technology teams. Its goal is to make engineering work more understandable and repeatable while reducing avoidable overhead.

> OMNORA is in early development. Only the capabilities listed under **Current capabilities** are implemented. Roadmap items are plans, not release guarantees.

## Principles

- **Local-first:** core workflows run on the user's machine.
- **Privacy by default:** no mandatory account, telemetry, or cloud service.
- **Useful offline:** core functionality does not require an internet connection.
- **Modular:** capabilities are independently testable and extensible.
- **Transparent:** reports explain findings and avoid unsupported claims.
- **Cross-platform:** target Windows, macOS, and Linux.

## Getting started

Requirements: Python 3.11 or newer.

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

Initialize the local SQLite store only when you want OMNORA to create it:

```bash
omnora init
```

## Source inventory

```bash
omnora inspect ./path/to/project
```

Reports source-file counts, line counts, blank lines, TODO/FIXME markers, and file counts by extension. It is read-only, does not execute source code, excludes common generated/vendor folders and symlinks, and applies file-count and file-size limits.

## Python maintainability analysis

```bash
omnora analyze-python ./path/to/project
```

This bounded AST analysis reports class/function counts and explainable signals for long functions, branch-heavy functions, and functions with many parameters. Complexity is a lightweight branch-count estimate, not a formal quality score. Findings are prompts for review, not proof of defects.

## Python duplicate-code candidates

```bash
omnora find-duplicates ./path/to/project
```

The detector compares function-body structure while normalizing local variable names and literal values. Results are similarity candidates for manual review, not proof that functions are behaviorally identical.

## Combined project health report

```bash
omnora health ./path/to/project
omnora health ./path/to/project --format json
```

Combines source inventory, Python structure, maintainability signals, duplicate candidates, TODO/FIXME markers, and analysis-coverage warnings into one prioritized report. JSON output is suitable for local scripts and future integrations. OMNORA intentionally avoids a misleading single-number quality score: each finding includes its category, evidence, and a suggested next step.

## Python test intelligence\n\nDiscover pytest/unittest-style test files and definitions without importing modules or running tests:\n\n```bash\nomnora discover-tests ./path/to/project\n```\n\nSummarize an existing JUnit XML report produced by your own test runner:\n\n```bash\nomnora test-results ./artifacts/junit.xml\nomnora test-results ./artifacts/junit.xml --format json\n```\n\nThe report parser is local, size-bounded, rejects DTD/entity declarations, and never executes tests. It reports pass/failure/error/skipped counts and duration.\n\nAll analysis commands require an explicitly supplied project path or report file. They are local and read-only: source files are not executed, modified, or uploaded.

## Python test intelligence

Discover pytest/unittest-style test files and definitions without importing modules or running tests:

```bash
omnora discover-tests ./path/to/project
```

Summarize an existing JUnit XML report produced by your own test runner:

```bash
omnora test-results ./artifacts/junit.xml
omnora test-results ./artifacts/junit.xml --format json
```

The report parser is local, size-bounded, rejects DTD/entity declarations, and never executes tests. It reports pass/failure/error/skipped counts and duration.


## Current capabilities

- Python package and command-line interface.
- Cross-platform per-user config/data directory resolution.
- Validated TOML configuration with safe defaults.
- Configurable console logging.
- Local SQLite storage with explicit initialization and schema versioning.
- Typed in-process event bus.
- Structured, read-only runtime diagnostics.
- Metadata-only module registry with API-version checks.
- Bounded, read-only source-tree inventory across common language extensions.
- Python AST maintainability signals.
- Python structural duplicate-code candidates.
- Combined, deterministic text/JSON project health reports.
- Static Python test discovery and bounded JUnit XML report ingestion.\n- Static Python test discovery and bounded JUnit XML report ingestion.
- Automated tests for the core platform and intelligence modules.

## Python-first roadmap

The Python foundation and local intelligence layer are being completed before introducing performance-critical Rust components. Planned Python milestones include:

- Project health and explainable engineering reports.
- Test discovery and test-result ingestion (without executing tests by default).
- Import/dependency graph analysis with cycle and coupling signals.
- Build/test/lint result parsing from user-provided local output.
- Local workflow automation with explicit previews and confirmation.
- Optional local AI explanations, disabled unless explicitly configured.
- More robust JSON/SARIF export and report baselines.

After the Python APIs, tests, resource limits, and documentation are stable, Rust can be introduced behind narrow, optional interfaces for measured performance bottlenecks. The Python implementation remains the portable reference behavior.

## Privacy and resource boundaries

- No mandatory account, telemetry, cloud service, or network connection.
- No automatic repository scanning.
- Explicit project path required for analysis.
- Symlinks and common generated/vendor directories are skipped.
- File-count and per-file size limits keep scans bounded.
- No source execution, modification, or upload.
- Any future integrations or automation must be opt-in and permission-scoped.

## Contributing

Read [CONTRIBUTING.md](CONTRIBUTING.md) before opening a pull request. Report security concerns using [SECURITY.md](SECURITY.md).

## License

OMNORA is licensed under the [Apache License 2.0](LICENSE).
