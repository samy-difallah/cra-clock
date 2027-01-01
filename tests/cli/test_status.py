"""Tests of the ``status`` command."""

import json
import re

import pytest
from rich.text import Text
from typer.testing import CliRunner

from cra_clock.cli import EXIT_PROBLEMS, app


def _plain(output):
    """Strip the terminal styles CI forces into Rich output."""
    return Text.from_ansi(output).plain


def _not_reported(invoke, case_id):
    """Record a not-reported decision, which stops every deadline."""
    result = invoke(
        "record",
        case_id,
        "decision",
        "--not-reported",
        "--rationale",
        "Not exploited.",
        "--at",
        "2026-11-23T15:00:00Z",
    )
    assert result.exit_code == 0, result.output


def test_json_is_the_status_document_of_one_case(invoke, case_id):
    """One case, every deadline stopped by the decision, exit 0."""
    _not_reported(invoke, case_id)
    result = invoke("status", case_id, "--format", "json")
    assert result.exit_code == 0, result.output
    document = json.loads(result.stdout)
    assert document["schema_version"] == "0.1.0"
    (case,) = document["cases"]
    assert case["case_id"] == case_id
    assert case["decision"] == "not_reported"
    assert [d["state"] for d in case["deadlines"]] == [
        "not_required",
        "not_required",
        "not_required",
    ]
    assert case["flags"] == []
    assert "next" not in case


@pytest.mark.parametrize(
    "line",
    ["occurred_at: 2026-11-31T10:00:00Z", "aware_at: 9999-12-31T10:00:00Z"],
)
def test_an_impossible_date_does_not_hide_the_other_cases(
    invoke, case_id, line
):
    """The case at fault is named on stderr; the other one is shown."""
    invoke(
        "open",
        "--kind",
        "incident",
        "--title",
        "T",
        "--aware-at",
        "2026-11-01T00:00:00Z",
    )
    file = invoke.root / case_id / "case.yaml"
    field = line.split(":")[0]
    kept = [
        given
        for given in file.read_text().splitlines()
        if not given.startswith(field)
    ]
    file.write_text("\n".join([*kept, line, ""]))
    result = invoke("status", "--format", "json")
    assert result.exit_code == EXIT_PROBLEMS
    shown = json.loads(result.stdout)["cases"]
    assert [case["case_id"] for case in shown] == ["2026-0002"]
    assert f"case.yaml:{len(kept) + 1}: {field}: " in result.stderr


def test_a_broken_case_does_not_hide_the_others(invoke, case_id):
    """Its problems go to stderr, the rest is shown, then exit 1."""
    (invoke.root / "2026-0009").mkdir()
    (invoke.root / ".git").mkdir()
    result = invoke("status", "--format", "json")
    assert result.exit_code == EXIT_PROBLEMS
    lines = result.stderr.splitlines()
    assert lines[0].startswith("Error: ")
    assert "2026-0009/case.yaml: cannot read" in lines[0]
    assert all(line.startswith("Error: ") for line in lines)
    cases = json.loads(result.stdout)["cases"]
    assert [c["case_id"] for c in cases] == [case_id]


def test_the_table_shows_states_and_ends_with_the_disclaimer(
    invoke, case_id, monkeypatch
):
    """Overdue cases first, how late to the minute, the last line warns."""
    # Wide enough that the disclaimer stays on one line.
    monkeypatch.setenv("COLUMNS", "250")
    _not_reported(invoke, case_id)
    opened = invoke(
        "open",
        "--kind",
        "incident",
        "--title",
        "[bold]Intrusion[/bold]",
        "--aware-at",
        "2026-11-20T09:00:00Z",
    )
    filed = invoke(
        "record",
        opened.stdout.strip(),
        "filed",
        "early-warning",
        "--at",
        "2026-11-20T10:00:00Z",
    )
    assert filed.exit_code == 0, filed.output
    result = invoke("status")
    assert result.exit_code == 0, result.output
    table = _plain(result.stdout)
    assert table.index("[bold]Intrusion[/bold]") < table.index(case_id)
    assert "filed on time" in table
    assert "overdue" in table
    assert "not required" in table
    assert "2 cases  ·  1 overdue" in table
    assert re.search(r"\d+d \d\dh \d\dm late", table)
    assert re.search(
        r"decision: none +decision missing +fields missing", table
    )
    assert "Missing for the notification:" in table
    assert table.splitlines()[-1].startswith("cra-clock is not legal advice")


def test_the_draft_hint_runs_as_copied(invoke, case_id, monkeypatch):
    """It gives the ``--root`` in use, on one line even at 80 columns."""
    monkeypatch.setenv("COLUMNS", "80")
    hint = f"cra-clock --root {invoke.root} draft {case_id} early-warning"
    assert f"  → {hint}\n" in _plain(invoke("status").stdout)


def test_the_table_survives_an_output_that_is_not_utf_8(tmp_path):
    """Piped output on Windows has no "▶": it is replaced, no crash."""
    runner = CliRunner(charset="cp1252")
    root = ["--root", str(tmp_path)]
    times = ["--aware-at", "2026-11-20T09:00:00Z"]
    opened = runner.invoke(
        app, [*root, "open", "--kind", "incident", "--title", "T", *times]
    )
    assert opened.exit_code == 0, opened.output
    result = runner.invoke(app, [*root, "status"])
    assert result.exit_code == 0, result.output
    assert "? Early warning · 24 h" in _plain(result.stdout)


def test_an_empty_root_has_no_case(invoke):
    """Nothing opened there yet: an empty document, exit 0."""
    invoke.root.mkdir()
    result = invoke("status", "--format", "json")
    assert result.exit_code == 0, result.output
    assert json.loads(result.stdout)["cases"] == []
