"""Tests of the ``record`` commands."""

import json

import pytest

from cra_clock.case import EVENTS_FILE, load_case
from cra_clock.cli import EXIT_PROBLEMS, EXIT_USAGE
from cra_clock.models import DecisionEvent, FiledEvent

AT = "2026-11-23T15:00:00+01:00"


def test_decision_prints_the_line_it_wrote(invoke, case_id):
    """The printed line is the event read back from the timeline."""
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
    line = json.loads(result.stdout)
    assert line["at"] == "2026-11-23T14:00:00Z"
    events = load_case(invoke.root / case_id).events
    assert isinstance(events[-1], DecisionEvent)
    assert (events[-1].reported, events[-1].by) == (False, "psirt@example.com")
    assert line["seq"] == events[-1].seq == len(events)


def test_at_defaults_to_now(invoke, case_id):
    """Without ``--at``, the fact is dated when it is recorded."""
    result = invoke("record", case_id, "fix-available")
    line = json.loads(result.stdout)
    assert line["at"] == line["recorded_at"]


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
        "notification cannot be filed before early_warning\n"
    )
    events = load_case(invoke.root / case_id).events
    assert [e.seq for e in events] == [1, 2, 3]
    assert isinstance(events[1], FiledEvent)
    assert events[1].reference == "SRP-42"


def test_decision_requires_a_choice(invoke, case_id):
    """``--reported`` or ``--not-reported`` must be given."""
    result = invoke("record", case_id, "decision", "--rationale", "Why.")
    assert result.exit_code == EXIT_USAGE


@pytest.mark.parametrize("case", ["2026-0009", "../outside"])
def test_an_unknown_case_is_reported(invoke, case_id, case):
    """A case folder that does not exist fails with its missing files."""
    result = invoke("record", case, "fix-available")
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
