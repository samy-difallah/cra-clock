"""End-to-end ``status`` and ``draft`` on the cases of docs/examples."""

import json

import pytest
from rich.text import Text

from cra_clock.cli import EXIT_PROBLEMS

DISCLAIMER_START = "cra-clock is not legal advice"
STATES = {
    "2026-0002": ["filed_late", "due_soon", "waiting"],
    "2026-0001": ["filed_on_time", "filed_on_time", "open"],
    "2026-0003": ["not_required", "not_required", "not_required"],
}
MISSING = {
    ("2026-0001", "early-warning"): [],
    ("2026-0001", "notification"): [],
    ("2026-0001", "final-report"): [],
    ("2026-0002", "early-warning"): [],
    ("2026-0002", "notification"): ["i32", "i39"],
    ("2026-0002", "final-report"): ["17", "i33", "i34", "i35", "i36"],
    ("2026-0003", "early-warning"): [],
    ("2026-0003", "notification"): ["v21"],
    ("2026-0003", "final-report"): ["16", "17", "v22", "v23", "v24", "v25"],
}

INCIDENT_BLOCK = """\
2026-0002  Ransomware on the build servers
incident · decision: reported   fields missing    filed late
                                           Due UTC            Remaining
Report                     State           local +01:00       or filed
───────────────────────────────────────────────────────────────────────────────
  Early warning · 24 h     filed late      2026-11-29 12:00   2026-11-29 15:30
                                           2026-11-29 13:00   2026-11-29 16:30
▶ Notification · 72 h      due soon        2026-12-01 12:00   0d 03h 00m left
                                           2026-12-01 13:00
  Final report · 1 month   waiting
  Missing for the notification: i32 i39
  → cra-clock draft 2026-0002 notification
"""


def _plain(output):
    """Strip the terminal styles CI forces into Rich output."""
    return Text.from_ansi(output).plain


def test_status_sorts_the_examples_and_shows_their_states(invoke):
    """Due soon first, then by next due time, then no next deadline."""
    result = invoke("status", "--format", "json")
    assert result.exit_code == 0, result.output
    document = json.loads(result.stdout)
    assert document["generated_at"] == "2026-12-01T09:00:00Z"
    cases = {case["case_id"]: case for case in document["cases"]}
    assert list(cases) == list(STATES)
    for case_id, states in STATES.items():
        deadlines = cases[case_id]["deadlines"]
        assert [d["state"] for d in deadlines] == states, case_id
    incident, vulnerability, not_reported = cases.values()
    assert incident["next"] == "notification.72h"
    assert incident["flags"] == ["fields_missing", "filed_late"]
    assert incident["deadlines"][1]["remaining_seconds"] == 3 * 3600
    assert incident["deadlines"][1]["missing"] == ["i32", "i39"]
    assert vulnerability["next"] == "final_report.vulnerability.14d"
    assert vulnerability["flags"] == []
    assert vulnerability["deadlines"][2]["due_at"] == "2026-12-09T09:00:00Z"
    assert not_reported["decision"] == "not_reported"
    assert "next" not in not_reported
    assert not_reported["flags"] == []


@pytest.mark.usefixtures("paris")
@pytest.mark.parametrize("columns", ["80", "120", None])
def test_status_table_has_one_layout_at_every_width(
    invoke, monkeypatch, columns
):
    """At 80 columns, at 120 and piped, nothing is cut nor wrapped."""
    if columns is None:
        monkeypatch.delenv("COLUMNS", raising=False)
    else:
        monkeypatch.setenv("COLUMNS", columns)
    result = invoke("status")
    assert result.exit_code == 0, result.output
    lines = [line.rstrip() for line in _plain(result.stdout).splitlines()]
    assert lines[0] == (
        "Status at 2026-12-01 09:00 UTC (10:00 local)"
        "  ·  3 cases  ·  1 due soon"
    )
    output = "\n".join(lines)
    assert f"\n\n{INCIDENT_BLOCK}\n" in output
    order = [output.index(f"\n{case_id}  ") for case_id in STATES]
    assert order == sorted(order)
    assert f"\n\n{DISCLAIMER_START}" in output


@pytest.mark.usefixtures("paris")
def test_status_table_shows_each_offset_when_they_differ(invoke):
    """Daylight saving time ends between the deadlines of one case."""
    path = invoke.root / "2026-0001" / "case.yaml"
    text = path.read_text(encoding="utf-8")
    assert text.count("aware_at: '2026-11-23") == 1
    path.write_text(
        text.replace("aware_at: '2026-11-23", "aware_at: '2026-10-23"),
        encoding="utf-8",
    )
    output = _plain(invoke("status", "2026-0001").stdout)
    assert "local +" not in output
    assert "+02:00" in output
    assert "+01:00" in output


@pytest.mark.parametrize(("case_id", "report"), list(MISSING))
def test_draft_writes_and_shows_each_report(invoke, case_id, report):
    """The JSON shown is the file written; exit 1 when fields miss."""
    expected = MISSING[case_id, report]
    result = invoke("draft", case_id, report, "--format", "json")
    assert result.exit_code == (EXIT_PROBLEMS if expected else 0)
    draft = json.loads(result.stdout)
    assert draft["generated_at"] == "2026-12-01T09:00:00Z"
    assert draft["missing"] == expected
    written = invoke.root / case_id / "reports" / f"{report}.json"
    assert json.loads(written.read_text(encoding="utf-8")) == draft


def test_draft_table_lists_missing_fields_first(invoke):
    """The notification of the incident starts with its two gaps."""
    result = invoke("draft", "2026-0002", "notification")
    assert result.exit_code == EXIT_PROBLEMS
    output = _plain(result.stdout)
    srp_ids = [
        cell
        for line in output.splitlines()
        if line.startswith("│") and (cell := line.split("│")[1].strip())
    ]
    assert srp_ids[:3] == ["i32", "i39", "15"]
    assert "2 required field(s) missing" in output
    assert output.rstrip().splitlines()[-1].startswith(DISCLAIMER_START)
