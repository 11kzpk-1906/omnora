"""Compare Python source summarization with the optional Rust accelerator."""

from __future__ import annotations

import argparse
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from omnora.intelligence._native import summarize_source  # noqa: E402


def python_reference(content: str) -> tuple[int, int, int, int]:
    lines = content.splitlines()
    normalized = content.upper()
    return (
        len(lines),
        sum(1 for line in lines if not line.strip()),
        normalized.count("TODO"),
        normalized.count("FIXME"),
    )


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--size-mib", type=int, default=8)
    parser.add_argument("--iterations", type=int, default=15)
    args = parser.parse_args()
    if args.size_mib < 1 or args.iterations < 1:
        parser.error("size-mib and iterations must be positive")

    line = b"def process_item(value):  # TODO review\n\n    return value  # FIXME\n"
    repetitions = max(1, (args.size_mib * 1024 * 1024) // len(line))
    raw_source = line * repetitions
    source = raw_source.decode("ascii")
    expected = python_reference(source)
    if summarize_source(source, raw_bytes=raw_source) != expected:
        raise RuntimeError("Native and Python source summaries do not match.")

    def measure(function) -> float:
        start = time.perf_counter()
        for _ in range(args.iterations):
            function()
        return time.perf_counter() - start

    python_seconds = measure(lambda: python_reference(source))
    selected_seconds = measure(
        lambda: summarize_source(source, raw_bytes=raw_source)
    )
    speedup = python_seconds / selected_seconds if selected_seconds else float("inf")

    print(f"Input: {len(raw_source) / (1024 * 1024):.2f} MiB")
    print(f"Iterations: {args.iterations}")
    print(
        "Summary: "
        f"lines={expected[0]}, blank={expected[1]}, "
        f"TODO={expected[2]}, FIXME={expected[3]}"
    )
    print(f"Python reference: {python_seconds:.4f}s")
    print(f"Selected implementation: {selected_seconds:.4f}s")
    print(f"Observed speedup: {speedup:.2f}x")
    print("No performance threshold is enforced; compare on the same machine.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
