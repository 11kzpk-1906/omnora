"""Defensive checks for XML reports accepted as local input."""

from __future__ import annotations


def reject_xml_dtd(content: bytes, *, report_name: str) -> None:
    """Reject document type and entity declarations across common XML encodings.

    XML's markup keywords are ASCII-compatible, but UTF-16/UTF-32 encodings
    interleave NUL bytes. Removing NULs before checking also catches those
    declarations without decoding an untrusted document first.
    """
    normalized = content.upper().replace(b"\\x00", b"")
    if b"<!DOCTYPE" in normalized or b"<!ENTITY" in normalized:
        raise ValueError(
            f"DTD and entity declarations are not allowed in {report_name}."
        )
