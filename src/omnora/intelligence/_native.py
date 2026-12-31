"""Optional native acceleration with a fully supported Python fallback."""

from __future__ import annotations


def _python_count_markers(content: str) -> tuple[int, int]:
    """Reference implementation; preserves Python Unicode semantics."""
    normalized = content.upper()
    return normalized.count("TODO"), normalized.count("FIXME")


def count_markers(
    content: str,
    *,
    raw_bytes: bytes | None = None,
) -> tuple[int, int]:
    """Count markers, using Rust for ASCII input when the extension is installed.

    The inspector passes its already-read bytes to avoid an extra encoding
    allocation. Callers without raw bytes still get the same optional path.
    """
    if raw_bytes is not None:
        native_input = raw_bytes if raw_bytes.isascii() else None
    else:
        native_input = content.encode("ascii") if content.isascii() else None

    if native_input is not None:
        try:
            from omnora_native import count_ascii_markers
        except (ImportError, OSError):
            pass
        else:
            native_result = count_ascii_markers(native_input)
            if native_result is not None:
                return native_result

    return _python_count_markers(content)
