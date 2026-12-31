"""Optional native acceleration with a fully supported Python fallback."""

from __future__ import annotations


def _python_count_markers(content: str) -> tuple[int, int]:
    """Reference implementation; preserves Python Unicode semantics."""
    normalized = content.upper()
    return normalized.count("TODO"), normalized.count("FIXME")


def count_markers(content: str) -> tuple[int, int]:
    """Count TODO/FIXME markers, using Rust only for ASCII source text."""
    if content.isascii():
        try:
            from omnora_native import count_ascii_markers
        except ImportError:
            pass
        else:
            native_result = count_ascii_markers(content.encode("ascii"))
            if native_result is not None:
                return native_result

    return _python_count_markers(content)
