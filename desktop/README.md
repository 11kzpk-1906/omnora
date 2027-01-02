# OMNORA Desktop

Local-first desktop application for OMNORA. The dashboard is built with React 19, TypeScript, Vite, Tailwind CSS v4, shadcn/ui-style primitives, Framer Motion, TanStack Query, Zustand (theme state), and Recharts (diagnostics chart); the native desktop host uses Tauri 2 and Rust.

The UI talks only to the local Python backend on your machine: the native
Tauri host manages a Python sidecar (`omnora.desktop_bridge`), while browser
development proxies to the local FastAPI service (`omnora.api`). No account,
telemetry, or cloud service is involved.

## Prerequisites

- Node.js 22+
- pnpm 10 (`corepack enable && corepack prepare pnpm@10 --activate`)
- The OMNORA Python package installed in editable mode (from the repository
  root):

  ```bash
  python -m pip install -e ".[api]"
  ```

## Development

```bash
pnpm install
pnpm dev
```

The dev server runs at <http://127.0.0.1:5173> and proxies `/api` requests
to the Python API at `http://127.0.0.1:8000` (see `vite.config.ts`). For
browser development that needs the API, run it from the repository root:

```bash
python -m uvicorn omnora.api.app:app --host 127.0.0.1 --port 8000
```

If the API is not running, the dashboard shows an offline state instead of
placeholder data.

## Native desktop shell

The Tauri 2 host is in `src-tauri/`. It uses a minimal capability set and
does not enable shell, filesystem, process, or updater permissions. The
Python package remains the source of truth for analysis and persistence.

The window icon and platform icon assets live in `src-tauri/icons/` (PNG,
ICO, and ICNS). Run the frontend and native host in separate terminals:

Terminal 1:

```bash
pnpm dev -- --host 127.0.0.1
```

Terminal 2:

```bash
pnpm native:run
```

The native window loads the Vite development URL. Production builds use
`../dist` as the frontend asset directory, so run `pnpm build` before a
production native build. Installer bundling remains a later milestone; the
shell is not yet a self-contained distributable.

## Scripts

| Command             | Description                                      |
| ------------------- | ------------------------------------------------ |
| `pnpm dev`          | Start the Vite dev server with HMR               |
| `pnpm lint`         | Run ESLint                                       |
| `pnpm build`        | Type-check (`tsc -b`) and build for production   |
| `pnpm preview`      | Preview the production build locally             |
| `pnpm native:run`   | Run the Tauri native host                        |
| `pnpm native:check` | Type-check the Rust native host                  |

Desktop changes are checked in CI by the Desktop CI and Desktop Native CI workflows
(`.github/workflows/desktop-ci.yml` and `.github/workflows/desktop-ci-main.yml`
for frontend lint/build, and `.github/workflows/desktop-native-ci.yml` for
Rust formatting, Clippy, bridge tests, and native tests on Windows, Linux,
and macOS).

## Notes

- **Themes**: light, dark, and system (top-bar toggle, persisted in
  `localStorage`, applied before first paint). Colors are semantic tokens
  built on `light-dark()` — components should use tokens from
  `src/index.css`, never hard-coded colors.
- **Loading states**: first load uses layout-matched skeleton cards
  (delayed so fast local responses never flash), with `aria-busy` and a
  polite live status region for assistive technology.
- **Accessibility**: skip link, visible focus rings, `aria-current` nav
  state, and reduced-motion support are built in.
- **Panels**: registered projects (from the local registry) and per-check
  diagnostics (name, status, details) are rendered from the API payload;
  both degrade to guidance text when the API is offline.
- **Desktop views**: Overview, Projects, Diagnostics, and Settings are
  reachable from the sidebar. Projects supports local-storage onboarding,
  project registration, and bounded read-only inspection with visible
  counters and source-file totals; Diagnostics can be refreshed on demand;
  Settings exposes the local theme preference and privacy notes.
- **Run analysis**: when local storage is initialized and at least one
  project is registered, the Overview action opens Projects and inspects the
  first registered project through the managed backend.


## UI foundation

Reusable primitives live in `src/components/ui/`:

- `Button`: primary, secondary, outline, ghost, and danger variants; small, medium, large, and icon sizes.
- `Badge`: neutral, brand, success, warning, and danger semantic states.
- `Card`: composable header, title, description, content, and footer sections.
- `cn`: conditional class composition with Tailwind conflict resolution.

Use semantic theme tokens from `src/index.css` for colors, surfaces, borders, focus rings, and status states. Primitive styles are centralized in `src/App.css`; avoid adding one-off colors or duplicating component styles.


## Native Python bridge

The Tauri desktop host starts a managed, persistent Python sidecar using
`python -u -m omnora.desktop_bridge`. Install the local OMNORA package into
the Python environment used by the desktop process before launching:

```powershell
# From the repository root
python -m pip install -e .
```

The host resolves Python in this order:

1. `OMNORA_PYTHON` when set to a Python executable path.
2. A `.venv` found in the current directory or up to three parent directories.
3. `python` on Windows, or `python3` then `python` on macOS/Linux.

To select a specific interpreter, set `OMNORA_PYTHON` before starting the
desktop app:

```powershell
$env:OMNORA_PYTHON = "C:\\Path\\To\\Python\\python.exe"
```

The bridge uses bounded JSON-lines messages over stdin/stdout. Its allowlist
contains health, dashboard, project-list, explicit-path source inspection,
project registration, and explicit local-database initialization. Registration
updates only the OMNORA local registry; project code is never executed, project
files are never modified or uploaded, and the bridge never initializes the
database implicitly. Local storage is created only after an explicit
`initialize_storage` request from the desktop UI.
Standard output is reserved for protocol messages; diagnostic messages are
sent to standard error.

The host keeps one sidecar process per app session, serializes requests, caps
requests and responses, and times out stalled responses after 60 seconds.
Read-only calls recover transparently if the sidecar exits unexpectedly;
registration is not retried automatically, keeping repeated requests
idempotent-safe. On Windows the sidecar is spawned without a console window,
and the child process is stopped when the app exits. The existing FastAPI
service remains available for browser-based development, while the native
Tauri app uses the sidecar directly.

To exercise the Python and Rust bridge contract tests locally:

```bash
python -m pytest tests/test_desktop_bridge.py
pnpm build
cargo test --manifest-path src-tauri/Cargo.toml
```
