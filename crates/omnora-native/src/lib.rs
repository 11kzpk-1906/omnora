//! Optional native accelerators for OMNORA.
//!
//! The extension is deliberately small and optional. Python remains the
//! reference implementation and handles all non-ASCII source text.

use pyo3::prelude::*;

fn count_ascii_matches(haystack: &[u8], needle: &[u8]) -> usize {
    let mut count = 0;
    let mut offset = 0;

    while offset + needle.len() <= haystack.len() {
        let candidate = &haystack[offset..offset + needle.len()];
        if candidate.eq_ignore_ascii_case(needle) {
            count += 1;
            offset += needle.len();
        } else {
            offset += 1;
        }
    }

    count
}

/// Count ASCII TODO/FIXME markers without allocating an uppercase copy.
///
/// Returns None for non-ASCII input so the Python implementation can retain
/// Python's exact Unicode uppercasing semantics.
#[pyfunction]
fn count_ascii_markers(content: &[u8]) -> Option<(usize, usize)> {
    if !content.is_ascii() {
        return None;
    }

    Some((
        count_ascii_matches(content, b"TODO"),
        count_ascii_matches(content, b"FIXME"),
    ))
}

#[pymodule]
fn omnora_native(module: &Bound<'_, PyModule>) -> PyResult<()> {
    module.add_function(wrap_pyfunction!(count_ascii_markers, module)?)?;
    Ok(())
}

#[cfg(test)]
mod tests {
    use super::count_ascii_matches;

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
}
