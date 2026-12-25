# Contributing to OMNORA

Thanks for considering a contribution.

## Before you start

- Check existing issues and pull requests for related work.
- For substantial changes, open an issue first to discuss the approach.
- Keep changes focused and explain the problem they solve.
- Do not submit code that accesses systems, repositories, or data without clear user authorization.

## Development setup

OMNORA requires Python 3.11 or newer.

```bash
git clone https://github.com/11kzpk-1906/omnora.git
cd omnora
python -m venv .venv
python -m pip install -e ".[dev]"
```

## Quality checks

Run these before opening a pull request:

```bash
ruff check .
pytest
mypy src
```

## Pull requests

Include:
- A clear description of the problem and solution.
- Tests for changed behavior.
- Documentation updates when commands or user-facing behavior change.
- Notes about compatibility, privacy, or security implications.

Keep the project local-first. Network access, telemetry, and external AI providers must be opt-in and documented.
