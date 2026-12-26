"""Tests of the atomic writes and synced appends."""

import errno
from pathlib import Path

import pytest

from cra_clock.case import append_line, write_atomic


def test_write_atomic_replaces_the_file_and_leaves_no_temporary(tmp_path):
    """The new content replaces the old one; only the file remains."""
    target = tmp_path / "case.yaml"
    target.write_text("old\n")
    write_atomic(target, "new\n")
    assert target.read_text() == "new\n"
    assert list(tmp_path.iterdir()) == [target]


def test_a_failed_write_keeps_the_old_file(tmp_path, monkeypatch):
    """When the rename fails, only the old file is left; the error names it."""
    target = tmp_path / "case.yaml"
    target.write_text("old\n")

    def fail(self, other):
        """Fail like a full disk would."""
        raise OSError(errno.ENOSPC, "disk full")

    monkeypatch.setattr(Path, "replace", fail)
    with pytest.raises(OSError, match="disk full") as caught:
        write_atomic(target, "new\n")
    assert caught.value.filename == str(target)
    assert target.read_text() == "old\n"
    assert list(tmp_path.iterdir()) == [target]


def test_append_line_adds_one_line_at_the_end(tmp_path):
    """Each call adds one complete line; the file is created first."""
    target = tmp_path / "events.jsonl"
    append_line(target, "{}")
    append_line(target, "[]")
    assert target.read_text() == "{}\n[]\n"
