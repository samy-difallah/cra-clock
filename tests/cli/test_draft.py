"""Tests of the ``draft`` command."""

import json

from rich.text import Text

from cra_clock.cli import EXIT_PROBLEMS

FINAL_REPORT_DETAILS = """\
details:
  measures_taken: Patched the update service.
  user_measures: Update to 2.1.1.
  update_details: Signature check restored.
  severity: Critical.
  impact: Remote code execution.
"""


def _plain(output):
    """Strip the terminal styles CI forces into Rich output."""
    return Text.from_ansi(output).plain


def test_json_is_the_file_written_and_missing_fields_exit_1(invoke, case_id):
    """The JSON shown is the draft file; required fields still missing."""
    result = invoke("draft", case_id, "early-warning", "--format", "json")
    assert result.exit_code == EXIT_PROBLEMS
    path = invoke.root / case_id / "reports" / "early-warning.json"
    assert result.stderr == f"written to {path}\n"
    shown = json.loads(result.stdout)
    assert shown == json.loads(path.read_text())
    assert shown["missing"] == ["3", "5", "6", "7"]


def test_the_table_lists_missing_fields_first_then_the_disclaimer(invoke):
    """Missing rows lead, values are never markup, the last line warns."""
    opened = invoke(
        "open",
        "--kind",
        "incident",
        "--title",
        "[bold]Intrusion[/bold]",
        "--aware-at",
        "2026-11-23T14:05:00+01:00",
    )
    result = invoke("draft", opened.stdout.strip(), "notification")
    assert result.exit_code == EXIT_PROBLEMS
    lines = _plain(result.stdout).splitlines()
    cells = [line.split("│")[1].strip() for line in lines if "│" in line]
    assert [cell for cell in cells if cell][:2] == ["i32", "i39"]
    assert lines[-1].startswith("cra-clock is not legal advice")
    early = invoke("draft", opened.stdout.strip(), "early-warning")
    assert "[bold]Intrusion[/bold]" in _plain(early.stdout)


def test_a_complete_final_report_exits_0(invoke, case_id):
    """With every required field, the draft is complete."""
    case_file = invoke.root / case_id / "case.yaml"
    case_file.write_text(case_file.read_text() + FINAL_REPORT_DETAILS)
    fixed = invoke(
        "record", case_id, "fix-available", "--at", "2026-11-25T09:00:00Z"
    )
    assert fixed.exit_code == 0, fixed.output
    result = invoke("draft", case_id, "final-report")
    assert result.exit_code == 0, result.output
    table = _plain(result.stdout)
    assert "0 required field(s) missing" in table
    assert "2026-11-25T09:00:00Z" in table
    assert "local" in table
    assert "fill in if available" in table


def test_an_unknown_case_is_reported(invoke):
    """A case folder that does not exist fails before any draft."""
    result = invoke("draft", "2026-0009", "early-warning")
    assert result.exit_code == EXIT_PROBLEMS
    assert "case.yaml: cannot read" in result.stderr
    assert not (invoke.root / "2026-0009").exists()
