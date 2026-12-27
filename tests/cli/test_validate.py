"""Tests of the ``validate`` command."""

import pytest
from rich.text import Text
from typer.testing import CliRunner

from cra_clock.case import CASE_FILE, EVENTS_FILE
from cra_clock.cli import EXIT_PROBLEMS, app


def _plain(output):
    """Strip the terminal styles CI forces into Rich output."""
    lines = Text.from_ansi(output).plain.splitlines()
    return "\n".join(line.rstrip() for line in lines)


def _break(invoke, case_id):
    """Add an unknown field, a wrong choice and an event out of order.

    Returns:
        The number of the last line of the case file.
    """
    case_file = invoke.root / case_id / CASE_FILE
    with case_file.open("a", encoding="utf-8") as file:
        file.write("'[red]colour': red\nsource:\n  type: rumour\n")
    with (invoke.root / case_id / EVENTS_FILE).open("a") as file:
        file.write(
            '{"seq": 2, "type": "filed", "report": "notification",'
            ' "at": "2026-11-23T15:00:00Z",'
            ' "recorded_at": "2026-11-23T15:00:00Z"}\n'
        )
    return case_file.read_text(encoding="utf-8").count("\n")


def test_valid_cases_are_listed_and_exit_0(invoke, case_id):
    """One line per case on stdout, the summary on stderr."""
    (invoke.root / ".git").mkdir()
    result = invoke("validate")
    assert result.exit_code == 0
    assert _plain(result.stdout) == f"✓ {case_id}  no problem"
    assert _plain(result.stderr) == "\n1 case checked  ·  all valid"


@pytest.mark.parametrize("columns", ["80", "120", None])
def test_problems_are_grouped_by_case_with_file_line_and_field(
    invoke, case_id, monkeypatch, columns
):
    """At 80 columns, at 120 and piped; a long message wraps in place."""
    if columns is None:
        monkeypatch.delenv("COLUMNS", raising=False)
    else:
        monkeypatch.setenv("COLUMNS", columns)
    last = _break(invoke, case_id)
    (invoke.root / "2026-0009").mkdir()
    result = invoke("validate")
    assert result.exit_code == EXIT_PROBLEMS
    gap = "\n" + " " * 23 if columns != "120" else " "
    field = f"case.yaml:{last - 2}".ljust(17)
    choice = f"case.yaml:{last}".ljust(17)
    assert _plain(result.stdout) == (
        f"✗ {case_id}  3 problems\n"
        f"    {field}  [red]colour: Extra inputs are not permitted\n"
        f"    {choice}  source.type: Input should be 'scanner', 'advisory',"
        f"{gap}'researcher' or 'manual'\n"
        "    events.jsonl:2     notification cannot be filed before"
        " early_warning\n"
        "✗ 2026-0009  2 problems\n"
        "    case.yaml          cannot read: No such file or directory\n"
        "    events.jsonl       cannot read: No such file or directory"
    )
    assert _plain(result.stderr) == "\n2 cases checked  ·  2 with problems"


def test_one_case_among_others(invoke, case_id):
    """Only the case given is checked."""
    (invoke.root / "2026-0009").mkdir()
    result = invoke("validate", case_id)
    assert result.exit_code == 0
    assert _plain(result.stderr) == "\n1 case checked  ·  all valid"


def test_the_markers_survive_an_output_that_is_not_utf_8(tmp_path):
    """Piped output on Windows has no "✗": it is replaced, no crash."""
    (tmp_path / "2026-0009").mkdir()
    runner = CliRunner(charset="cp1252")
    result = runner.invoke(app, ["--root", str(tmp_path), "validate"])
    assert result.exit_code == EXIT_PROBLEMS, result.output
    assert "? 2026-0009  2 problems" in _plain(result.stdout)


def test_an_empty_root_has_no_case(invoke):
    """Before the first ``open``, there is nothing to check."""
    invoke.root.mkdir()
    result = invoke("validate")
    assert result.exit_code == 0
    assert result.stdout == ""
    assert _plain(result.stderr) == "0 cases checked"
