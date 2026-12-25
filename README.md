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

## Current capabilities

- Python package and command-line interface.
- Cross-platform per-user config/data directory resolution.
- Validated TOML configuration with safe defaults.
- Configurable console logging.
- Local SQLite storage with an explicit initialization command and schema version.
- Typed in-process event bus.
- Structured, read-only runtime diagnostics.
- Metadata-only module registry with API-version checks.
- Automated tests for core configuration, storage, events, logging, and registry.

## Development roadmap

The first seven foundation steps are now represented in the repository:

1. **Project foundation** — package metadata, CLI, CI, contribution and security guidance.
2. **Configuration** — validated TOML settings and cross-platform user directories.
3. **Logging** — predictable configurable logging without collecting project data.
4. **Local storage** — versioned SQLite schema, initialized explicitly by the user.
5. **Event system** — typed in-process events and subscription lifecycle.
6. **Diagnostics and module contracts** — explainable local checks and a metadata-only registry. No third-party plugin code is loaded.
7. **Integration and quality** — CLI commands, tests, and architecture documentation.

Next product phases:

- **Code:** user-authorized project inspection and explainable code-quality signals.
- **Debug:** local diagnostic workflows and error investigation.
- **Build:** test and build result summaries.
- **Flow:** repeatable developer workflow automation.
- **Intelligence:** optional local AI and explicitly configured external providers.
- **Integrations:** opt-in Git provider connections with clear permission boundaries.
- **Interfaces:** desktop workspace first, with an optional self-hosted web interface later.

## Privacy and safety boundaries

The core CLI does not upload project files or diagnostic data. It does not scan repositories automatically. Future project analysis must operate only on paths explicitly supplied by the user. Network-enabled integrations must be opt-in, documented, and separable from offline functionality.

## Contributing

Read [CONTRIBUTING.md](CONTRIBUTING.md) before opening a pull request. Report security concerns using [SECURITY.md](SECURITY.md).

## License

OMNORA is licensed under the [Apache License 2.0](LICENSE).
