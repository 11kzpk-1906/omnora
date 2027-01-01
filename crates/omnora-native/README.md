# omnora-native

Optional PyO3 accelerator for OMNORA. The default Python installation does not
need Rust or this extension. Python remains the reference implementation and
fallback for every operation.

## Accelerated operations

| Python function | Native function | Contract |
| --- | --- | --- |
| `count_markers` | `count_ascii_markers(bytes)` | Returns `(todo, fixme)` for ASCII input, or `None` for non-ASCII input. |
| `summarize_source` | `summarize_ascii_source(bytes)` | Returns `(lines_total, blank_lines, todo, fixme)` for ASCII input, or `None` for non-ASCII input. |

The extension exposes `API_VERSION` and `__version__`, and `omnora doctor`
reports whether it is active. Non-ASCII input is always handled by Python so
Unicode line-breaking, whitespace, and uppercasing semantics remain unchanged.

## Build and test

```bash
cargo fmt --all -- --check
cargo clippy --workspace --all-targets -- -D warnings
cargo test --workspace
maturin build --release --manifest-path crates/omnora-native/Cargo.toml --out dist-native
python -m pip install --no-deps --find-links dist-native omnora-native
PYTHONPATH=src python -m pytest -q tests/test_native_fallback.py tests/test_native_extension.py tests/test_inspector.py
```

Run the informational benchmarks from the repository root:

```bash
python benchmarks/benchmark_native_markers.py --size-mib 8 --iterations 15
python benchmarks/benchmark_native_source.py --size-mib 8 --iterations 15
```

Benchmarks verify behavioral parity before reporting timings and never enforce
a performance threshold. Measurements are machine-dependent.
