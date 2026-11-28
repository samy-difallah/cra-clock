"""Tests of the event line models."""

import pytest
from pydantic import ValidationError

from cra_clock.models import (
    EVENT_ADAPTER,
    DecisionEvent,
    FiledEvent,
    FixAvailableEvent,
    OpenedEvent,
    Report,
    RetractedEvent,
)


@pytest.mark.parametrize(
    ("extra", "model"),
    [
        ({"type": "opened"}, OpenedEvent),
        (
            {"type": "decision", "reported": False, "rationale": "Not ours."},
            DecisionEvent,
        ),
        ({"type": "fix_available"}, FixAvailableEvent),
        ({"type": "filed", "report": "notification"}, FiledEvent),
        ({"type": "retracted", "seq": 3, "retracts": 2}, RetractedEvent),
    ],
)
def test_each_type_reads_as_its_model(event_data, extra, model):
    """The ``type`` field picks the model of the line."""
    assert isinstance(EVENT_ADAPTER.validate_python(event_data | extra), model)


def test_a_line_round_trips_in_json(event_data):
    """A line written by cra-clock reads back as the same event."""
    line = event_data | {
        "type": "filed",
        "report": "early_warning",
        "reference": "SRP-42",
        "by": "psirt@example.com",
    }
    event = EVENT_ADAPTER.validate_python(line)
    assert event.report is Report.EARLY_WARNING
    assert EVENT_ADAPTER.validate_json(EVENT_ADAPTER.dump_json(event)) == event


def test_absent_fields_are_left_out_of_a_line(event_data):
    """No null in the line: ``by`` and ``reference`` are left out."""
    event = EVENT_ADAPTER.validate_python(
        event_data | {"type": "filed", "report": "final_report"}
    )
    assert EVENT_ADAPTER.dump_json(event) == (
        b'{"seq":1,"type":"filed","at":"2026-11-23T13:05:00Z",'
        b'"recorded_at":"2026-11-23T13:05:00Z","report":"final_report"}'
    )


def test_an_unknown_type_is_an_error(event_data):
    """Only the five event types of the contract are accepted."""
    with pytest.raises(ValidationError):
        EVENT_ADAPTER.validate_python(event_data | {"type": "drafted"})


def test_at_may_equal_or_precede_recorded_at(event_data):
    """Facts are recorded when or after they happen."""
    EVENT_ADAPTER.validate_python(event_data)
    earlier = event_data | {"at": "2026-11-23T13:04:59Z"}
    EVENT_ADAPTER.validate_python(earlier)


def test_at_later_than_recorded_at_is_an_error(event_data):
    """A fact cannot be recorded before it happens, even by a second."""
    later = event_data | {"at": "2026-11-23T13:05:01Z"}
    with pytest.raises(ValidationError, match="recorded_at"):
        EVENT_ADAPTER.validate_python(later)


@pytest.mark.parametrize("seq", [0, -1, True, "1"])
def test_seq_is_a_positive_integer(event_data, seq):
    """``seq`` counts lines from 1, as an integer."""
    with pytest.raises(ValidationError, match="seq"):
        EVENT_ADAPTER.validate_python(event_data | {"seq": seq})


@pytest.mark.parametrize("rationale", [None, ""])
def test_a_decision_needs_a_rationale(event_data, rationale):
    """A decision without its reason is an error."""
    decision = event_data | {"type": "decision", "reported": True}
    with pytest.raises(ValidationError, match="rationale"):
        EVENT_ADAPTER.validate_python(decision | {"rationale": rationale})


def test_reported_is_a_bool(event_data):
    """``"yes"`` is not a decision."""
    decision = event_data | {"type": "decision", "rationale": "r"}
    with pytest.raises(ValidationError, match="reported"):
        EVENT_ADAPTER.validate_python(decision | {"reported": "yes"})


@pytest.mark.parametrize("retracts", [3, 4])
def test_a_retraction_cancels_an_earlier_line(event_data, retracts):
    """A line cannot retract itself or a line written after it."""
    retraction = event_data | {"type": "retracted", "seq": 3}
    with pytest.raises(ValidationError, match="retracts"):
        EVENT_ADAPTER.validate_python(retraction | {"retracts": retracts})
