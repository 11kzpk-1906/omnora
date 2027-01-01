//! Optional native accelerators for OMNORA.
//!
//! The extension is deliberately small and optional. Python remains the
//! reference implementation and handles all non-ASCII source text.

#![forbid(unsafe_code)]

use pyo3::prelude::*;
use pyo3::types::PyBytes;

const API_VERSION: u32 = 1;

fn count_ascii_matches(haystack: &[u8], needle: &[u8]) -> usize {
    let first = needle[0];
    let mut count = 0;
    let mut next_allowed = 0;

    for position in memchr::memchr2_iter(
        first.to_ascii_lowercase(),
        first.to_ascii_uppercase(),
        haystack,
    ) {
        if position < next_allowed || position + needle.len() > haystack.len() {
            continue;
        }
        let candidate = &haystack[position..position + needle.len()];
        if candidate.eq_ignore_ascii_case(needle) {
            count += 1;
            next_allowed = position + needle.len();
        }
    }

    count
}

fn is_python_ascii_whitespace(byte: u8) -> bool {
    matches!(byte, 0x09..=0x0D | 0x1C..=0x20)
}

fn is_ascii_line_break(byte: u8) -> bool {
    matches!(byte, b'\n' | 0x0B | 0x0C | b'\r' | 0x1C | 0x1D | 0x1E)
}

fn line_is_blank(line: &[u8]) -> bool {
    line.iter().all(|&byte| is_python_ascii_whitespace(byte))
}

fn summarize_ascii_lines_common(bytes: &[u8]) -> (usize, usize) {
    let mut lines = 0;
    let mut blank_lines = 0;
    let mut start = 0;
    let mut breaks = memchr::memchr2_iter(b'\n', b'\r', bytes).peekable();

    while let Some(position) = breaks.next() {
        lines += 1;
        if line_is_blank(&bytes[start..position]) {
            blank_lines += 1;
        }
        if bytes[position] == b'\r' && position + 1 < bytes.len() && bytes[position + 1] == b'\n' {
            let skipped = breaks.next();
            debug_assert_eq!(skipped, Some(position + 1));
            start = position + 2;
        } else {
            start = position + 1;
        }
    }
    if start < bytes.len() {
        lines += 1;
        if line_is_blank(&bytes[start..]) {
            blank_lines += 1;
        }
    }

    (lines, blank_lines)
}

fn has_rare_ascii_line_breaks(bytes: &[u8]) -> bool {
    memchr::memchr3(0x0B, 0x0C, 0x1C, bytes).is_some()
        || memchr::memchr2(0x1D, 0x1E, bytes).is_some()
}

fn summarize_ascii_lines_generic(bytes: &[u8]) -> (usize, usize) {
    let mut lines = 0;
    let mut blank_lines = 0;
    let mut index = 0;

    while index < bytes.len() {
        lines += 1;
        let mut blank = true;
        while index < bytes.len() && !is_ascii_line_break(bytes[index]) {
            if !is_python_ascii_whitespace(bytes[index]) {
                blank = false;
            }
            index += 1;
        }
        if blank {
            blank_lines += 1;
        }
        if index < bytes.len() {
            if bytes[index] == b'\r' && index + 1 < bytes.len() && bytes[index + 1] == b'\n' {
                index += 2;
            } else {
                index += 1;
            }
        }
    }

    (lines, blank_lines)
}

/// Count lines and blank lines exactly like `str.splitlines()` plus `str.strip()`.
fn summarize_ascii_lines(bytes: &[u8]) -> (usize, usize) {
    if has_rare_ascii_line_breaks(bytes) {
        summarize_ascii_lines_generic(bytes)
    } else {
        summarize_ascii_lines_common(bytes)
    }
}

/// Count ASCII TODO/FIXME markers without allocating an uppercase copy.
///
/// Returns None for non-ASCII input so the Python implementation can retain
/// Python's exact Unicode uppercasing semantics.
#[pyfunction]
fn count_ascii_markers(content: &Bound<'_, PyBytes>) -> Option<(usize, usize)> {
    let bytes = content.as_bytes();
    if !bytes.is_ascii() {
        return None;
    }

    Some((
        count_ascii_matches(bytes, b"TODO"),
        count_ascii_matches(bytes, b"FIXME"),
    ))
}

/// Summarize ASCII source in one pass for the source-inventory scanner.
///
/// Returns `(lines_total, blank_lines, todo_markers, fixme_markers)`.
/// Non-ASCII input returns None so Python preserves Unicode line-breaking and
/// whitespace semantics.
#[pyfunction]
fn summarize_ascii_source(content: &Bound<'_, PyBytes>) -> Option<(usize, usize, usize, usize)> {
    let bytes = content.as_bytes();
    if !bytes.is_ascii() {
        return None;
    }

    let (lines_total, blank_lines) = summarize_ascii_lines(bytes);
    Some((
        lines_total,
        blank_lines,
        count_ascii_matches(bytes, b"TODO"),
        count_ascii_matches(bytes, b"FIXME"),
    ))
}

#[pymodule]
fn omnora_native(module: &Bound<'_, PyModule>) -> PyResult<()> {
    module.add("API_VERSION", API_VERSION)?;
    module.add("__version__", env!("CARGO_PKG_VERSION"))?;
    module.add_function(wrap_pyfunction!(count_ascii_markers, module)?)?;
    module.add_function(wrap_pyfunction!(summarize_ascii_source, module)?)?;
    Ok(())
}

#[cfg(test)]
mod tests {
    use super::{
        count_ascii_matches, is_ascii_line_break, is_python_ascii_whitespace, summarize_ascii_lines,
    };

    fn reference_summarize_lines(bytes: &[u8]) -> (usize, usize) {
        let mut lines = 0;
        let mut blank_lines = 0;
        let mut index = 0;

        while index < bytes.len() {
            let start = index;
            while index < bytes.len() && !is_ascii_line_break(bytes[index]) {
                index += 1;
            }
            lines += 1;
            if bytes[start..index]
                .iter()
                .all(|&byte| is_python_ascii_whitespace(byte))
            {
                blank_lines += 1;
            }
            if index < bytes.len() {
                if bytes[index] == b'\r' && index + 1 < bytes.len() && bytes[index + 1] == b'\n' {
                    index += 2;
                } else {
                    index += 1;
                }
            }
        }

        (lines, blank_lines)
    }

    fn check_all_sequences(prefix: &mut Vec<u8>, alphabet: &[u8], depth: usize) {
        assert_eq!(
            summarize_ascii_lines(prefix),
            reference_summarize_lines(prefix)
        );
        if depth == 0 {
            return;
        }
        for &byte in alphabet {
            prefix.push(byte);
            check_all_sequences(prefix, alphabet, depth - 1);
            prefix.pop();
        }
    }

    #[test]
    fn counts_case_insensitive_markers_without_overlapping_matches() {
        let source = b"TODO todo ToDo FIXME fixme";
        assert_eq!(count_ascii_matches(source, b"TODO"), 3);
        assert_eq!(count_ascii_matches(source, b"FIXME"), 2);
    }

    #[test]
    fn returns_zero_when_markers_are_absent() {
        assert_eq!(count_ascii_matches(b"ordinary source", b"TODO"), 0);
    }

    #[test]
    fn summarizes_lines_like_python_splitlines() {
        assert_eq!(summarize_ascii_lines(b""), (0, 0));
        assert_eq!(summarize_ascii_lines(b"a\n"), (1, 0));
        assert_eq!(summarize_ascii_lines(b"\n"), (1, 1));
        assert_eq!(summarize_ascii_lines(b"\n\n"), (2, 2));
        assert_eq!(summarize_ascii_lines(b"a\n\nb"), (3, 1));
        assert_eq!(summarize_ascii_lines(b"a\r\nb"), (2, 0));
        assert_eq!(summarize_ascii_lines(b"a\r\n"), (1, 0));
        assert_eq!(summarize_ascii_lines(b"a\r\r"), (2, 1));
    }

    #[test]
    fn treats_all_ascii_python_line_boundaries_and_whitespace() {
        assert_eq!(summarize_ascii_lines(b"a\x0bb\x0cc\x1cd\x1de\x1ef"), (6, 0));
        assert_eq!(summarize_ascii_lines(b" \t\x1f"), (1, 1));
        assert_eq!(summarize_ascii_lines(b"\x1c"), (1, 1));
    }

    #[test]
    fn matches_reference_for_all_short_ascii_sequences() {
        let alphabet = [b'a', b' ', b'\t', b'\n', b'\r', 0x0B, 0x1C, 0x1F];
        let mut prefix = Vec::new();
        check_all_sequences(&mut prefix, &alphabet, 4);
    }
}
