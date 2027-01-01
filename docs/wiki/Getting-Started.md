# Getting Started

## Requirements

- Python 3.11 or newer.
- Git.
- Windows, macOS, or Linux.

The project CI currently validates Python 3.11–3.14.

## Install from source

Clone the repository and create a virtual environment:

```bash
git clone https://github.com/11kzpk-1906/omnora.git
cd omnora
python -m venv .venv
```

Activate it:

**Windows PowerShell**
```powershell
.venv\Scripts\Activate.ps1
```

**macOS / Linux**
```bash
source .venv/bin/activate
```

Install the package and development tools:

```bash
python -m pip install -e ".[dev]"
```

Verify the installation:

```bash
omnora --help
omnora version
omnora doctor
```

## Initialize local storage

SQLite storage is created only when explicitly initialized or when a command requires a write:

```bash
omnora init
```

You do not need to initialize the database to run read-only analysis commands.

Optional local store maintenance:

```bash
omnora integrity
omnora activity
omnora backup ./omnora-backup.sqlite3
omnora restore-backup ./omnora-backup.sqlite3
omnora prune --keep-snapshots 20 --keep-activity 500
omnora export-data ./omnora-export.json
```

Use explicit paths, review exports before sharing, and pass `--overwrite` only when you intend to replace an existing backup or export file. `prune` previews unless `--apply` is passed, and `restore-backup` preserves the current local store in a timestamped pre-restore copy by default.

## Analyze a project

Use an explicit path to a project you want to inspect:

```bash
omnora inspect ./path/to/project
omnora health ./path/to/project
omnora assess-risk ./path/to/project
```

Use JSON output when another tool needs to consume the report:

```bash
omnora health ./path/to/project --format json
omnora assess-risk ./path/to/project --format json
```

## Optional components

Install API dependencies only if you intend to run the local API:

```bash
python -m pip install -e ".[api]"
python -m uvicorn omnora.api.app:app --host 127.0.0.1 --port 8000
```

The Rust accelerator is optional. The standard installation remains Python-only. See [Architecture](Architecture.md#optional-rust-accelerator-experimental).

Local AI explanations require a locally running Ollama instance and an explicit model name. See [Intelligence](Intelligence.md#optional-local-ai-explanations).

## Configuration

OMNORA reads an optional `config.toml` from the platform's user configuration directory. Currently supported settings include:

- `general.log_level`
- `storage.database_path`
- `workspaces.paths`

Configuration is validated. Unknown sections and keys are rejected rather than silently ignored.

## Next steps

- Read the [CLI Reference](CLI-Reference.md).
- Review [Security & Privacy](Security-and-Privacy.md) before analyzing sensitive projects.
- See the [Development Guide](Development.md) if you want to contribute.
