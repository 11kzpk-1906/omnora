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

## First code intelligence command

Point OMNORA at a project directory you explicitly choose:

```bash
omnora inspect ./path/to/project
```

The first inspector reports source-file counts, line counts, blank lines, TODO/FIXME markers, and file counts by extension. It is read-only, does not execute source code, excludes common generated/vendor folders and symlinks, and applies file-count and file-size limits. It does not upload project contents.

## Python maintainability analysis

Analyze Python files in a directory you explicitly choose:

```bash
omnora analyze-python ./path/to/project
```

This read-only, bounded AST analysis reports class/function counts and explainable signals for long functions, branch-heavy functions, and functions with many parameters. It skips common generated/vendor directories, symlinks, oversized files, and files with syntax errors. Complexity is a lightweight branch-count estimate, not a formal quality score; findings are prompts for review, not proof of defects. Source files are never executed, changed, or uploaded.

## Python duplicate-code candidates

Find Python functions with matching normalized AST structure:

```bash
omnora find-duplicates ./path/to/project
```

The detector compares function-body structure while normalizing local variable names and literal values. It ignores small bodies, skips syntax-error files and common generated/vendor directories, and applies file-count, file-size, and result-group limits. Results are similarity candidates for manual review, not proof that functions are behaviorally identical. Analysis is local, read-only, and never executes or uploads source files.

## Combined project health report

Generate a single explainable report from the source inventory, Python maintainability signals, and structural duplicate-code candidates:

```bash
omnora report ./path/to/project
```

The report combines counts and evidence-backed review suggestions. It intentionally does not assign a single quality score: findings are limited signals, not a definitive judgment of code quality. It is read-only, bounded by the same file-count and file-size limits, and does not execute or upload source files.

## Current capabilities

- Python package and command-line interface.
- Cross-platform per-user config/data directory resolution.
- Validated TOML configuration with safe defaults.
- Configurable console logging.
- Local SQLite storage with an explicit initialization command and schema version.
- Typed in-process event bus.
- Structured, read-only runtime diagnostics.
- Metadata-only module registry with API-version checks.
- Explicit-path, bounded, read-only source-tree inspection.
- Combined project health report using source inventory and Python intelligence signals.\n- Automated tests for core configuration, storage, events, logging, registry, and inspection.

## Development roadmap

The first seven foundation steps establish the core platform. The first Code Intelligence increment is now implemented as a conservative source-tree inventory.

Next product phases:

- **Code insights:** maintainability signals, complexity estimates, and actionable explanations.
- **Debug:** local diagnostic workflows and error investigation.
- **Build:** test and build result summaries.
- **Flow:** repeatable developer workflow automation.
- **Intelligence:** optional local AI and explicitly configured external providers.
- **Integrations:** opt-in Git provider connections with clear permission boundaries.
- **Interfaces:** desktop workspace first, with an optional self-hosted web interface later.

## Privacy and safety boundaries

The core CLI does not upload project files or diagnostic data. It does not scan repositories automatically. Project inspection runs only against a path explicitly supplied by the user. It reads supported text source files, skips symlinks and common generated/vendor directories, and applies bounded resource limits. Network-enabled integrations must be opt-in, documented, and separable from offline functionality.

## Contributing

Read [CONTRIBUTING.md](CONTRIBUTING.md) before opening a pull request. Report security concerns using [SECURITY.md](SECURITY.md).

## License

OMNORA is licensed under the [Apache License 2.0](LICENSE).
