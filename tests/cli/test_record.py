"""Tests of the ``record`` commands."""

import pytest
from rich.text import Text

from cra_clock.case import CASE_FILE, EVENTS_FILE, load_case
from cra_clock.cli import EXIT_PROBLEMS, EXIT_USAGE
from cra_clock.models import DecisionEvent, FiledEvent

AT = "2026-11-23T15:00:00+01:00"


def _plain(output):
    """Strip the terminal styles CI forces into Rich output."""
    return Text.from_ansi(output).plain


def test_decision_is_recorded_and_shown(invoke, case_id):
    """The event is read back from the timeline and shown on one line."""
    result = invoke(
        "record",
        case_id,
        "decision",
        "--not-reported",
        "--rationale",
        "Not exploited.",
        "--at",
        AT,
        "--by",
        "psirt@example.com",
    )
    assert result.exit_code == 0, result.output
    assert _plain(result.stdout) == (
        f"✓ {case_id} #2  decision: not reported  2026-11-23 14:00 UTC\n"
    )
    events = load_case(invoke.root / case_id).events
    assert isinstance(events[-1], DecisionEvent)
    assert (events[-1].reported, events[-1].by) == (False, "psirt@example.com")
    assert events[-1].seq == len(events)


def test_at_defaults_to_now(invoke, case_id):
    """Without ``--at``, the fact is dated when it is recorded."""
    result = invoke("record", case_id, "fix-available")
    assert result.exit_code == 0, result.output
    event = load_case(invoke.root / case_id).events[-1]
    assert event.at == event.recorded_at


@pytest.mark.parametrize("columns", ["80", "120", None])
def test_each_event_is_one_readable_line(
    invoke, case_id, monkeypatch, columns
):
    """At 80 columns, at 120 and piped; the reference is plain text."""
    if columns is None:
        monkeypatch.delenv("COLUMNS", raising=False)
    else:
        monkeypatch.setenv("COLUMNS", columns)
    reference = "[red]" + "SRP-42 " * 20 + "end"
    shown = [
        _plain(invoke("record", case_id, *args, "--at", AT).stdout)
        for args in (
            ("decision", "--reported", "--rationale", "Exploited."),
            ("filed", "early-warning", "--reference", reference),
            ("filed", "notification"),
            ("fix-available",),
            ("retract", "5"),
            ("retract", "3"),
            ("retract", "2"),
        )
    ]
    events = [
        "#2  decision: reported",
        f"#3  early warning filed ({reference})",
        "#4  notification filed",
        "#5  fix available",
        "#6  retracts #5 (fix available)",
        "#7  retracts #3 (early warning filed)",
        "#8  retracts #2 (decision: reported)",
    ]
    assert shown == [
        f"✓ {case_id} {event}  2026-11-23 14:00 UTC\n" for event in events
    ]


def test_filed_and_retract_follow_the_timeline_rules(invoke, case_id):
    """Filing order and retraction rules apply on the command line."""
    early = invoke(
        "record", case_id, "filed", "early-warning", "--reference", "SRP-42"
    )
    assert early.exit_code == 0, early.output
    assert invoke("record", case_id, "retract", "2").exit_code == 0
    refused = invoke("record", case_id, "filed", "notification")
    assert refused.exit_code == EXIT_PROBLEMS
    assert refused.stdout == ""
    assert refused.stderr == (
        f"Error: {case_id}: notification cannot be filed before"
        " early-warning\n"
        f"       first: cra-clock --root {invoke.root} record {case_id}"
        " filed early-warning\n"
    )
    events = load_case(invoke.root / case_id).events
    assert [e.seq for e in events] == [1, 2, 3]
    assert isinstance(events[1], FiledEvent)
    assert events[1].reference == "SRP-42"


@pytest.mark.parametrize(
    ("args", "message"),
    [
        (
            ("fix-available", "--at", "2999-01-01T01:00:00+01:00"),
            "--at 2999-01-01T00:00:00Z is in the future",
        ),
        (("retract", "0"), "{case}: no event #0 to retract"),
        (("retract", "2"), "{case}: no event #2 to retract"),
        (("retract", "1"), "{case}: opened events cannot be retracted"),
        (
            ("decision", "--reported", "--rationale", ""),
            "--rationale: Field required",
        ),
    ],
)
def test_a_refused_event_is_explained_in_cli_terms(
    invoke, case_id, args, message
):
    """Options and event numbers, never the names of the contract."""
    result = invoke("record", case_id, *args)
    assert result.exit_code == EXIT_PROBLEMS
    assert result.stdout == ""
    assert result.stderr == f"Error: {message.format(case=case_id)}\n"
    assert len(load_case(invoke.root / case_id).events) == 1


def test_a_fix_on_an_incident_is_named_as_the_command(invoke):
    """``fix-available``, as typed, not the event's ``fix_available``."""
    args = ("--kind", "incident", "--title", "T")
    invoke("open", *args, "--aware-at", "2026-11-23T13:05:00Z")
    result = invoke("record", "2026-0001", "fix-available")
    assert result.stderr == (
        "Error: 2026-0001: fix-available is accepted only on vulnerability"
        " cases\n"
    )


def test_a_repeated_fact_names_the_event_to_retract(invoke, case_id):
    """The hint retracts the earlier event, only if it is wrong."""
    root = f"cra-clock --root {invoke.root} record {case_id}"
    invoke("record", case_id, "filed", "early-warning")
    invoke("record", case_id, "filed", "notification")
    invoke("record", case_id, "fix-available")
    for args, message, seq in (
        (("filed", "notification"), "notification is already filed", 3),
        (("fix-available",), "fix-available is already recorded", 4),
    ):
        result = invoke("record", case_id, *args)
        assert result.exit_code == EXIT_PROBLEMS
        assert result.stdout == ""
        assert result.stderr == (
            f"Error: {case_id}: {message}, as event {seq}\n"
            f"       if #{seq} is wrong, first: {root} retract {seq}\n"
        )


def test_a_filing_dated_too_early_says_what_to_correct(invoke, case_id):
    """Either ``aware_at`` or the earlier filing may be the wrong date."""
    filed = ("record", case_id, "filed")
    result = invoke(*filed, "early-warning", "--at", "2026-11-23T13:04:59Z")
    assert result.exit_code == EXIT_PROBLEMS
    assert result.stdout == ""
    assert result.stderr == (
        f"Error: {case_id}: early-warning cannot be filed before aware-at,"
        " 2026-11-23T13:05:00Z\n"
        "       if aware_at is wrong, correct it in"
        f" {invoke.root / case_id / CASE_FILE}\n"
    )
    invoke(*filed, "early-warning", "--at", AT)
    result = invoke(*filed, "notification", "--at", "2026-11-23T13:59:59Z")
    assert result.exit_code == EXIT_PROBLEMS
    assert result.stdout == ""
    assert result.stderr == (
        f"Error: {case_id}: notification cannot be filed before"
        " early-warning, filed 2026-11-23T14:00:00Z as event 2\n"
        f"       if #2 is wrong, first: cra-clock --root {invoke.root}"
        f" record {case_id} retract 2\n"
    )
    events = load_case(invoke.root / case_id).events
    assert [e.seq for e in events] == [1, 2]


def test_a_filing_dated_too_late_says_what_to_retract(invoke, case_id):
    """The later filing may be the one with the wrong date."""
    record = ("record", case_id)
    invoke(*record, "filed", "early-warning", "--at", AT)
    invoke(*record, "filed", "notification", "--at", AT)
    invoke(*record, "retract", "2")
    late = ("filed", "early-warning", "--at", "2026-11-23T14:00:01Z")
    result = invoke(*record, *late)
    assert result.exit_code == EXIT_PROBLEMS
    assert result.stdout == ""
    assert result.stderr == (
        f"Error: {case_id}: early-warning cannot be filed after"
        " notification, filed 2026-11-23T14:00:00Z as event 3\n"
        f"       if #3 is wrong, first: cra-clock --root {invoke.root}"
        f" record {case_id} retract 3\n"
    )
    events = load_case(invoke.root / case_id).events
    assert [e.seq for e in events] == [1, 2, 3, 4]


def test_decision_requires_a_choice(invoke, case_id):
    """``--reported`` or ``--not-reported`` must be given."""
    result = invoke("record", case_id, "decision", "--rationale", "Why.")
    assert result.exit_code == EXIT_USAGE


def test_an_unknown_case_is_reported(invoke, case_id):
    """A case folder that does not exist fails with its missing files."""
    result = invoke("record", "2026-0009", "fix-available")
    assert result.exit_code == EXIT_PROBLEMS
    assert "case.yaml: cannot read" in result.stderr


def test_nothing_is_appended_to_a_last_line_without_newline(invoke, case_id):
    """The new event would join the last line and break both."""
    file = invoke.root / case_id / EVENTS_FILE
    cut = file.read_text().removesuffix("\n")
    file.write_text(cut)
    result = invoke("record", case_id, "fix-available")
    assert result.exit_code == EXIT_PROBLEMS
    assert "the last line must end with a newline" in result.stderr
    assert file.read_text() == cut
