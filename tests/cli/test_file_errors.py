"""Tests of the files that cannot be read or written: no traceback."""

import errno
import os

import pytest

from cra_clock.cli import EXIT_PROBLEMS

OPEN = ["open", "--kind", "incident", "--title", "T", "--aware-at"]
AWARE_AT = "2026-11-23T14:05:00Z"
ROOT_HINT = "       give the folder of your cases with --root DIR\n"


def _fail_with(code):
    """Return a function failing like the operating system would."""

    def fail(*_args):
        """Raise the error, which names no file, as a full disk does."""
        raise OSError(code, os.strerror(code))

    return fail


def _error(result):
    """Return the error shown, the command having failed cleanly."""
    assert result.exit_code == EXIT_PROBLEMS, result.output
    assert result.stdout == ""
    return result.stderr


def test_open_names_the_file_it_cannot_write(invoke, monkeypatch):
    """The case file is named, not its temporary file."""
    monkeypatch.setattr(os, "fsync", _fail_with(errno.ENOSPC))
    file = invoke.root / "2026-0001" / "case.yaml"
    assert _error(invoke(*OPEN, AWARE_AT)) == (
        f"Error: cannot write {file}: no space left on device\n"
    )


@pytest.mark.parametrize("command", [["status"], ["validate"]])
def test_a_missing_root_is_not_an_empty_one(invoke, command):
    """A mistyped root is an error: "0 cases" would hide a deadline."""
    assert _error(invoke(*command)) == (
        f"Error: no case root: {invoke.root} does not exist\n{ROOT_HINT}"
    )
    assert not invoke.root.exists()


@pytest.mark.parametrize(
    "command", [["status"], ["validate"], [*OPEN, AWARE_AT]]
)
def test_a_root_that_is_a_file(invoke, command):
    """The same error, whether the command reads cases or opens one."""
    invoke.root.write_text("")
    assert _error(invoke(*command)) == (
        f"Error: no case root: {invoke.root} is not a folder\n{ROOT_HINT}"
    )


def test_record_names_the_timeline_as_it_is(invoke, case_id, monkeypatch):
    """The path keeps its underscores; no hint blames the filing order."""
    monkeypatch.setattr(os, "fsync", _fail_with(errno.EIO))
    file = invoke.root / case_id / "events.jsonl"
    assert _error(invoke("record", case_id, "filed", "early-warning")) == (
        f"Error: cannot write {file}: input/output error\n"
    )


@pytest.mark.parametrize("output_format", ["table", "json"])
def test_draft_shows_no_draft_it_cannot_write(invoke, case_id, output_format):
    """Nothing on stdout: a draft shown is a draft written."""
    reports = invoke.root / case_id / "reports"
    reports.write_text("")
    result = invoke(
        "draft", case_id, "early-warning", "--format", output_format
    )
    assert _error(result) == f"Error: cannot write {reports}: file exists\n"


@pytest.mark.parametrize("command", ["status", "validate"])
def test_a_root_that_cannot_be_listed_is_not_an_empty_one(
    invoke, case_id, monkeypatch, command
):
    """An error, never "0 cases", which would hide a deadline."""

    def fail(path):
        """Deny access to the root."""
        code = errno.EACCES
        raise PermissionError(code, os.strerror(code), str(path))

    monkeypatch.setattr(os, "scandir", fail)
    assert _error(invoke(command)) == (
        f"Error: cannot read {invoke.root}: permission denied\n"
    )
