# OMNORA Core Foundation — Steps 1–7

This milestone establishes the local foundation before higher-level developer-productivity features are added.

| Step | Deliverable | Completion evidence |
| --- | --- | --- |
| 1 | Package, CLI, CI, contributor/security docs | Existing project scaffold |
| 2 | Validated TOML configuration | Defaults, parsing, validation tests |
| 3 | Configurable logging | Standard-library logger and invalid-level test |
| 4 | Local SQLite persistence | Explicit initialization and schema-version test |
| 5 | In-process event system | Publish, subscription, and unsubscribe test |
| 6 | Diagnostics and module contracts | Read-only checks and API-version-aware metadata registry |
| 7 | CLI integration, tests, documentation | `doctor`, `config-path`, `init`, core tests, this document |

## Scope intentionally deferred

- No dynamic third-party plugin loading.
- No automatic repository scanning.
- No telemetry, mandatory account, or network requirement.
- No AI provider dependency.
- No background daemon or automatic database creation.

## Local verification

From the repository root, install development dependencies and run:

```bash
python -m pip install -e ".[dev]"
ruff check .
pytest
```

The repository CI workflow runs lint and tests across its configured Python versions. A successful code write does not itself prove that CI has passed; check the Actions run for the actual result.
