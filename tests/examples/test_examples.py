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
  → cra-clock --root {root} draft 2026-0002 notification
"""

NOTIFICATION_DRAFT = """\
2026-0002  Notification draft
incident · SRP glossary 1.8 · 2 required fields missing
SRP    Field                                Value
────────────────────────────────────────────────────────────────────────────────
       Missing
i32    General information about the        missing
       nature of the incident
i39    Initial assessment                   missing

       Copied from the previous report
i31    Suspected of unlawful or malicious   Yes
       acts
i31    Description of the suspected acts    The attackers left a ransom note on
                                            the build servers.

       Optional
15     Considered sensitivity of            —
       information
16     Corrective or mitigating measures    The build servers are offline;
       taken                                releases are paused.
17     Corrective or mitigating measures    —
       users can take
18     Attack vector                        —
i33    Applied and ongoing mitigation       —
       measures
i34    Severity of the incident             —
i35    Impact of the incident               —
i36    Type of threat or root cause         —
i38    Date and time the incident           2026-11-27 23:15:00 UTC
       occurred                             2026-11-28 00:15:00 local +01:00
40     AR note                              —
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
    block = INCIDENT_BLOCK.format(root=invoke.root)
    assert f"\n\n{block}\n" in output
    order = [output.index(f"\n{case_id}  ") for case_id in STATES]
    assert order == sorted(order)
    assert f"\n\n{DISCLAIMER_START}" in output


@pytest.mark.usefixtures("paris")
def test_status_table_shows_each_offset_when_they_differ(invoke):
    """Daylight saving time ends between the deadlines of one case."""
    path = invoke.root / "2026-0001" / "case.yaml"
    text = path.read_text(encoding="utf-8")
    # Both move: occurred_at cannot be after aware_at.
    for field in ("aware_at", "occurred_at"):
        assert f"\n{field}: '2026-11-" in text
    path.write_text(
        text.replace("_at: '2026-11-", "_at: '2026-10-"), encoding="utf-8"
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


@pytest.mark.usefixtures("paris")
@pytest.mark.parametrize("columns", ["80", "120", None])
def test_draft_table_groups_the_fields_by_section(
    invoke, monkeypatch, columns
):
    """Missing fields lead; only the values use a wider terminal."""
    if columns is None:
        monkeypatch.delenv("COLUMNS", raising=False)
    else:
        monkeypatch.setenv("COLUMNS", columns)
    result = invoke("draft", "2026-0002", "notification")
    assert result.exit_code == EXIT_PROBLEMS
    lines = [line.rstrip() for line in _plain(result.stdout).splitlines()]
    output = "\n".join(lines)
    assert max(len(line) for line in lines) <= int(columns or 80)
    if columns == "120":
        value = "The build servers are offline; releases are paused."
        assert value in output
    else:
        assert output.startswith(f"{NOTIFICATION_DRAFT}\n{DISCLAIMER_START}")
