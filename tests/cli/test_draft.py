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
    assert result.stderr == f"Written to {path}\n"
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
    srp_ids = [line.split()[0] for line in lines if line.startswith("i")]
    assert srp_ids[:3] == ["incident", "i32", "i39"]
    assert "\n\ncra-clock is not legal advice" in "\n".join(lines)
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
    assert "complete: no required field missing" in table
    assert "2026-11-25 09:00:00 UTC" in table
    assert "local" in table
    assert "fill in if available" in table


def test_choices_are_shown_as_the_srp_form_labels_them(invoke, case_id):
    """Contract values become form labels; free text is left alone."""
    case_file = invoke.root / case_id / "case.yaml"
    case_file.write_text(
        case_file.read_text()
        + """\
product:
  name: fleet_agent
  version: 4.2.0
  type: important
  class: II
  end_of_support: false
details:
  measure_expected_shortly: already_exists
"""
    )
    table = _plain(invoke("draft", case_id, "early-warning").stdout)
    rows = {
        line.split()[0]: line.split("  ")[-1].strip()
        for line in (line.rstrip() for line in table.splitlines())
        if line[:1].isdigit()
    }
    assert rows["1"] == "Vulnerability"
    assert rows["6"] == "fleet_agent"
    assert rows["8"] == "Important"
    assert rows["9"] == "II"
    assert rows["11"] == "No"
    assert rows["13"] == "Already exists"


def test_the_i31_answer_and_its_description_are_told_apart(invoke):
    """Only the description is missing; once given, it is left alone."""
    opened = invoke(
        "open",
        "--kind",
        "incident",
        "--title",
        "T",
        "--aware-at",
        "2026-11-23T14:05:00+01:00",
    )
    case_id = opened.stdout.strip()
    case_file = invoke.root / case_id / "case.yaml"
    text = case_file.read_text() + "details:\n  suspected_malicious: 'yes'\n"
    case_file.write_text(text)
    table = _plain(invoke("draft", case_id, "early-warning").stdout)
    missing, required = table.split("Required")
    assert "Description of the suspected acts" in missing
    assert "Suspected of unlawful" not in missing
    assert "Suspected of unlawful" in required
    case_file.write_text(
        text + "  suspected_malicious_description: APT_29 note\n"
    )
    table = _plain(invoke("draft", case_id, "early-warning").stdout)
    assert "APT_29 note" in table


def test_a_long_word_is_folded_never_cut(invoke, case_id, monkeypatch):
    """A URL wider than the column is shown whole, to be copied."""
    monkeypatch.setenv("COLUMNS", "80")
    url = "https://example.com/" + "advisory" * 10
    case_file = invoke.root / case_id / "case.yaml"
    case_file.write_text(
        case_file.read_text() + f"details:\n  user_measures: {url}\n"
    )
    table = _plain(invoke("draft", case_id, "notification").stdout)
    values = "".join(line[44:].strip() for line in table.splitlines())
    assert url in values


def test_an_unknown_case_is_reported(invoke):
    """A case folder that does not exist fails before any draft."""
    result = invoke("draft", "2026-0009", "early-warning")
    assert result.exit_code == EXIT_PROBLEMS
    assert "case.yaml: cannot read" in result.stderr
    assert not (invoke.root / "2026-0009").exists()
