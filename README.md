# OMNORA

**Build better. Work smarter. Stay independent.**

OMNORA is an open-source, local-first engineering productivity toolkit. It is being designed for individual developers and technology teams who want practical tools for understanding projects, improving workflows, and reducing avoidable engineering overhead.

> OMNORA is at the beginning of development. Features and interfaces described in the roadmap are planned, not yet implemented.

## Principles

- **Local-first:** project analysis and core workflows should run on the user's machine.
- **Privacy by default:** no mandatory account, telemetry, or cloud service.
- **Useful offline:** core functionality must not require an internet connection.
- **Modular:** capabilities should be independently testable and extensible.
- **Transparent:** reports should explain their findings and avoid unsupported claims.
- **Cross-platform:** target Windows, macOS, and Linux.

## Project status

The initial release establishes the Python core and CLI foundation. The desktop and web applications, advanced analysis modules, and integrations will be introduced incrementally.

## Getting started

Requirements: Python 3.11 or newer.

```bash
# Clone the repository
git clone https://github.com/11kzpk-1906/omnora.git
cd omnora

# Create and activate a virtual environment
python -m venv .venv

# Windows PowerShell
.venv\Scripts\Activate.ps1

# macOS / Linux
source .venv/bin/activate

# Install in editable mode
python -m pip install -e ".[dev]"

# Check the CLI
omnora --help
omnora version
omnora doctor
```

## Current capabilities

- Initial Python package and command-line entry point.
- Version reporting.
- Local environment diagnostic command.
- No network calls required by the core CLI.

## Roadmap

| Area | Direction |
| --- | --- |
| Core | Configuration, structured diagnostics, local storage, event system |
| Code | Project inspection and explainable code-quality signals |
| Debug | Local diagnostic workflows and error investigation |
| Build | Test and build result summaries |
| Flow | Repeatable developer workflow automation |
| Sync | Optional Git provider integrations |
| Intelligence | Optional local AI and explicitly configured external providers |
| Automate | User-approved task automation |
| Desktop | Tauri desktop workspace |
| Web | Optional self-hosted team interface |

Roadmap items are goals, not release guarantees.

## Privacy

OMNORA's initial core does not transmit project files or diagnostic data. Future integrations that access networks or external providers must be explicit, documented, and opt-in. Never use OMNORA to inspect repositories or systems without authorization.

## Contributing

Contributions are welcome. Read [CONTRIBUTING.md](CONTRIBUTING.md) before opening a pull request. Please report security concerns privately as described in [SECURITY.md](SECURITY.md).

## License

OMNORA is licensed under the [Apache License 2.0](LICENSE).
