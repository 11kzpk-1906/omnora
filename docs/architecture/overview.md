# OMNORA architecture overview

## Design goals

OMNORA is designed as a local-first, modular engineering toolkit. The initial implementation uses a Python package and CLI as the foundation. Desktop and web interfaces are planned consumers of stable core capabilities.

## Initial boundaries

- `src/omnora/`: installable Python package and CLI.
- `tests/`: automated tests.
- `docs/`: architecture and user documentation.
- `.github/workflows/`: repository automation.

## Planned core components

The following components are architectural directions and are not all implemented yet:

1. Configuration: explicit, validated user settings.
2. Diagnostics: explainable checks with structured results.
3. Storage: local SQLite persistence where needed.
4. Events: typed internal events for decoupled modules.
5. Plugins: versioned extension interface with permission boundaries.
6. Modules: independently testable capabilities such as code analysis and build insights.

## Privacy and execution model

Core commands should work offline. Any network-enabled integration must be opt-in, clearly identified, and separable from local functionality. Project access should be scoped to paths the user explicitly supplies.

## Evolution

New modules should depend on documented core interfaces rather than reaching into one another's internals. Avoid introducing background services or heavyweight dependencies until a demonstrated use case requires them.
