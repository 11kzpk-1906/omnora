# OMNORA Desktop

Local-first desktop application for OMNORA. The dashboard is built with React 19, TypeScript, Vite, Tailwind CSS v4, shadcn/ui-style primitives, Framer Motion, TanStack Query, Zustand (theme state), and Recharts (diagnostics chart); the native desktop host uses Tauri 2 and Rust.

The UI talks only to the local Python API (`omnora.api`) on your machine.
No account, telemetry, or cloud service is involved.

## Prerequisites

- Node.js 22+
- pnpm 10 (`corepack enable && corepack prepare pnpm@10 --activate`)
- The OMNORA Python API running locally (from the repository root):

  ```bash
  python -m pip install -e ".[api]"
  python -m uvicorn omnora.api.app:app --host 127.0.0.1 --port 8000
  ```

## Development

```bash
pnpm install
pnpm dev
```

The dev server runs at <http://127.0.0.1:5173> and proxies `/api` requests
to the Python API at `http://127.0.0.1:8000` (see `vite.config.ts`). If the
API is not running, the dashboard shows an offline state instead of our
placeholder data.

## Native desktop shell

The Tauri 2 host is in `src-tauri/`. It uses a minimal capability set and
does not enable shell, filesystem, process, or updater permissions. The
Python package remains the source of truth for analysis and persistence.

For the current development scaffold, run the Vite frontend and native host
in separate terminals:

Terminal 1:

```bash
pnpm dev -- --host 127.0.0.1
```

Terminal 2:

```bash
pnpm native:run
```

The native window loads the Vite development URL. Production builds use
`../dist` as the frontend asset directory. Installer bundling and managed
Python sidecar lifecycle are intentionally separate follow-up milestones;
the shell is not yet a self-contained distributable.

## Scripts

| Command        | Description                                   |
| -------------- | --------------------------------------------- |
| `pnpm dev`     | Start the Vite dev server with HMR            |
| `pnpm lint`    | Run ESLint                                    |
| `pnpm build`   | Type-check (`tsc -b`) and build for production |
| `pnpm preview` | Preview the production build locally          |

Desktop changes are checked in CI by the Desktop CI and Desktop Native CI workflows
(`.github/workflows/desktop-ci.yml` for pull requests,
`.github/workflows/desktop-ci-main.yml` for `main`).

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

If the Python executable is not named `python` or is not on PATH, set
`OMNORA_PYTHON` to its full executable path before starting the desktop app:

```powershell
$env:OMNORA_PYTHON = "C:\\Path\\To\\Python\\python.exe"
```

The bridge uses bounded JSON-lines messages over stdin/stdout. Its initial
allowlist contains read-only health, dashboard, project-list and explicit-path
source-inspection operations. Project code is never executed, project files
are never modified or uploaded, and the bridge does not initialize the
database implicitly. Standard output is reserved for protocol messages;
diagnostic messages are sent to standard error. The existing FastAPI service
remains available for browser-based development, while the native Tauri app
uses the sidecar directly.
