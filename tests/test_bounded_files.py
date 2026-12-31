"""Tests for shared bounded source-file reading."""

from pathlib import Path

import pytest

from omnora.intelligence._bounded_files import FileLimitExceeded, read_bounded_bytes


def test_reads_a_file_within_the_byte_limit(tmp_path: Path) -> None:
    source = tmp_path / "source.py"
    source.write_bytes(b"value = 1\\n")

    assert read_bounded_bytes(source, max_bytes=32) == b"value = 1\\n"


def test_rejects_a_file_that_already_exceeds_the_limit(tmp_path: Path) -> None:
    source = tmp_path / "source.py"
    source.write_bytes(b"x" * 16)

    with pytest.raises(FileLimitExceeded, match="size limit"):
        read_bounded_bytes(source, max_bytes=8)


def test_rejects_a_file_that_grows_after_the_stat_check(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    source = tmp_path / "growing.py"
    source.write_bytes(b"x")
    original_open = Path.open

    def open_and_grow(
        path: Path, mode: str = "r", *args: object, **kwargs: object
    ):
        stream = original_open(path, mode, *args, **kwargs)
        if path == source and mode == "rb":
            source.write_bytes(b"x" * 16)
        return stream

    monkeypatch.setattr(Path, "open", open_and_grow)

    with pytest.raises(FileLimitExceeded, match="size limit"):
        read_bounded_bytes(source, max_bytes=8)


def test_rejects_non_positive_byte_limits(tmp_path: Path) -> None:
    source = tmp_path / "source.py"
    source.write_bytes(b"x")

    with pytest.raises(ValueError, match="positive"):
        read_bounded_bytes(source, max_bytes=0)
