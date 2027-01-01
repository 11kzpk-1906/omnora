# Development Guide

## Repository structure

Important areas include:

- `src/omnora/` — Python package and CLI.
- `src/omnora/core/` — shared core functionality.
- `src/omnora/intelligence/` — analysis features.
- `src/omnora/api/` — optional local API.
- `desktop/` — React + TypeScript + Tauri application.
- `crates/omnora-native/` — optional PyO3 accelerator.
- `tests/` — Python test suite.
- `benchmarks/` — informational benchmarks.
- `docs/` — project documentation.

## Python setup

```bash
python -m venv .venv
```

Activate the environment, then:

```bash
python -m pip install -e ".[dev]"
```

## Quality checks

The repository's CI is the authoritative source for required checks. Common local checks include:

```bash
ruff check .
mypy src
pytest
```

When coverage is required, use the threshold configured by the current CI workflow rather than assuming a local run is equivalent.

## Desktop development

The desktop app uses pnpm. Check `desktop/package.json` for the current scripts and the Tauri documentation for platform-specific system prerequisites.

## Rust accelerator

The optional extension is in `crates/omnora-native/`. Python must remain the reference implementation and a supported fallback. Any optimization should include correctness tests and a reproducible benchmark; benchmark results are machine-dependent.

Build and test the extension locally:

```bash
cargo fmt --all -- --check
cargo clippy --workspace --all-targets -- -D warnings
cargo test --workspace
maturin build --release --manifest-path crates/omnora-native/Cargo.toml --out dist-native
python -m pip install --no-deps --find-links dist-native omnora-native
PYTHONPATH=src python -m pytest -q tests/test_native_fallback.py tests/test_native_extension.py
python benchmarks/benchmark_native_markers.py --size-mib 8 --iterations 15
python benchmarks/benchmark_native_source.py --size-mib 8 --iterations 15
```

See [`crates/omnora-native/README.md`](../../crates/omnora-native/README.md) for the native API contract and CI commands.

## Contribution workflow

1. Start from an up-to-date `main`.
2. Create a focused branch for one feature or fix.
3. Keep changes modular and avoid unrelated refactors.
4. Add or update tests and documentation.
5. Run relevant checks locally.
6. Open a pull request with scope, design notes, tests, and limitations.
7. Do not merge until the required checks pass and the PR has been reviewed.

## Engineering rules

- Preserve local-first and privacy-first behavior.
- Keep core dependencies minimal.
- Make optional capabilities genuinely optional.
- Prefer explainable findings with evidence.
- Avoid executing user project code.
- Bound file and report processing.
- Keep Python as the source of truth for core behavior.
- Add Rust only when profiling justifies it.
- Never claim a planned capability is implemented.
