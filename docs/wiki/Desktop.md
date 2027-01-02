# Desktop Application

## Overview

The desktop project is in `desktop/` and uses:

- React
- TypeScript
- Vite
- Tauri 2
- Rust for the native host
- pnpm for JavaScript package management

The UI is intended to present local project information and analysis from OMNORA's Python engine.

## Current implementation areas

The repository currently includes frontend foundations for:

- Dashboard and application shell with Overview, Projects, Diagnostics, and
  Settings navigation.
- Explicit local-storage initialization onboarding.
- Registered project listing, registration dialog, and bounded read-only
  project inspection.
- Diagnostics visualization with on-demand refresh.
- API connection/status integration.
- Theme preferences (light, dark, and system).
- Shared UI components and utility modules.
- Tauri native host and Python bridge.

The exact feature completeness can change; inspect the current source and CI before treating a screen as production-ready.

## Python integration

The Tauri host manages a persistent Python child process over bounded JSON-lines messages and exposes it to the frontend through a narrow Tauri IPC command. This keeps Python as the primary application logic while allowing the desktop interface to request explicitly allowed operations: status, dashboard, project listing, source inspection, explicit local-database initialization, and project registration.

Project registration only updates the local OMNORA registry; it never scans or modifies project files. Source inspection is bounded and read-only, and local storage is initialized only when the user explicitly requests it. Read-only bridge calls recover after an unexpected sidecar exit, while registration and initialization are not retried automatically. The host enforces request/response size limits and a response timeout, starts the sidecar without a Windows console window, and stops it when the app exits. Python executable resolution prefers `OMNORA_PYTHON`, then a nearby `.venv`, then the platform default.

The bridge remains an internal interface. Keep requests bounded, validate inputs at the boundary, and avoid exposing arbitrary command execution.

## Development

Use the package scripts defined in `desktop/package.json`; do not assume commands or script names without checking that file first.

A typical frontend workflow is:

```bash
cd desktop
pnpm install
pnpm run
```

For native development, install the Tauri prerequisites for your operating system and use the scripts documented by the desktop package.

## Build health

The desktop frontend and native host have separate checks. A passing frontend build does not prove that the Tauri application packages successfully on every operating system.

Before a desktop release, verify:

- Frontend lint/type/build checks.
- Rust formatting and native compilation.
- Tauri icons and platform bundle resources.
- Python sidecar startup and shutdown.
- Desktop-to-Python request/response behavior.
- Windows, macOS, and Linux packaging.

## Design principles

- Keep the interface focused on actionable engineering information.
- Avoid adding dependencies without a clear product need.
- Preserve keyboard accessibility and sensible empty/error/loading states.
- Do not make cloud connectivity mandatory for local workflows.
