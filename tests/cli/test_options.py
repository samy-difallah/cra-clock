"""Tests of what the commands share: the current time they pass on."""

import json
from datetime import datetime

import pytest

from cra_clock.case import load_case

AWARE_AT = "2026-11-23T13:05:00Z"
EARLY_WARNING_DUE = "2026-11-24T13:05:00Z"


@pytest.fixture
def set_clock(monkeypatch):
    """Return a function setting the time the commands read.

    Returns:
        A function taking that time in RFC 3339.
    """

    def set_to(value):
        """Make ``datetime.now`` return that time."""

        class FixedDatetime(datetime):
            """A ``datetime`` whose ``now`` never moves."""

            @classmethod
            def now(cls, tz=None):
                """Return the time set."""
                return datetime.fromisoformat(value)

        monkeypatch.setattr("cra_clock.cli.options.datetime", FixedDatetime)

    return set_to


def _open(invoke):
    """Open an incident at the time set and return its ID."""
    result = invoke(
        "open", "--kind", "incident", "--title", "T", "--aware-at", AWARE_AT
    )
    assert result.exit_code == 0, result.output
    return result.stdout.strip()


@pytest.mark.parametrize(
    ("clock", "expected"),
    [
        ("2026-11-24T13:04:59.999999Z", "2026-11-24T13:05:00Z"),
        ("2026-11-24T13:05:00Z", "2026-11-24T13:05:00Z"),
        ("2026-11-24T13:05:00.000001Z", "2026-11-24T13:05:01Z"),
        ("2026-12-31T23:59:59.500000Z", "2027-01-01T00:00:00Z"),
    ],
)
def test_every_command_rounds_now_up_to_the_second(
    invoke, set_clock, clock, expected
):
    """The times written and shown are whole seconds, never earlier."""
    set_clock(clock)
    case_id = _open(invoke)
    recorded = invoke("record", case_id, "filed", "early-warning")
    assert recorded.exit_code == 0, recorded.output
    events = (invoke.root / case_id / "events.jsonl").read_text().splitlines()
    for event in map(json.loads, events):
        assert (event["at"], event["recorded_at"]) == (expected, expected)
    for command in (["status"], ["draft", case_id, "notification"]):
        shown = json.loads(invoke(*command, "--format", "json").stdout)
        assert shown["generated_at"] == expected


@pytest.mark.parametrize(
    ("clock", "unfiled", "filed"),
    [
        (EARLY_WARNING_DUE, "due_soon", "filed_on_time"),
        ("2026-11-24T13:05:00.000001Z", "overdue", "filed_late"),
    ],
)
def test_rounding_never_hides_a_missed_deadline(
    invoke, set_clock, clock, unfiled, filed
):
    """A fraction of a second after the due time is already late."""
    set_clock(clock)
    case_id = _open(invoke)

    def state():
        """Return the state of the early warning."""
        shown = json.loads(invoke("status", "--format", "json").stdout)
        return shown["cases"][0]["deadlines"][0]["state"]

    assert state() == unfiled
    invoke("record", case_id, "filed", "early-warning")
    assert state() == filed


def test_a_time_given_by_the_user_keeps_its_fraction(invoke, set_clock):
    """``--at`` is recorded as given, never rounded."""
    set_clock(EARLY_WARNING_DUE)
    case_id = _open(invoke)
    at = "2026-11-24T10:00:00.250000+00:00"
    result = invoke("record", case_id, "filed", "early-warning", "--at", at)
    assert result.exit_code == 0, result.output
    event = load_case(invoke.root / case_id).events[-1]
    assert event.at.isoformat() == at
