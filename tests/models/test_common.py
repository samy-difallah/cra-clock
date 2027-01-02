"""Tests of the timestamp type and the base model shared by every model."""

from datetime import UTC, datetime, timedelta, timezone

import pytest
from pydantic import TypeAdapter, ValidationError

from cra_clock.models import Source, Timestamp

timestamp = TypeAdapter(Timestamp)
INSTANT = datetime(2026, 11, 23, 13, 5, tzinfo=UTC)


@pytest.mark.parametrize(
    "value",
    [
        "2026-11-23T13:05:00Z",
        "2026-11-23T14:05:00+01:00",
        "2026-11-23T08:05:00-05:00",
        datetime(2026, 11, 23, 14, 5, tzinfo=timezone(timedelta(hours=1))),
    ],
)
def test_timestamp_is_stored_in_utc(value):
    """Offsets are kept as the instant they denote, converted to UTC."""
    parsed = timestamp.validate_python(value)
    assert parsed == INSTANT
    assert parsed.tzinfo is UTC


def test_timestamp_keeps_fractions_of_a_second():
    """Fractional seconds are part of RFC 3339 and are kept."""
    parsed = timestamp.validate_python("2026-11-23T13:05:00.250Z")
    assert parsed == INSTANT + timedelta(milliseconds=250)


@pytest.mark.parametrize(
    "value",
    [
        "2026-11-23T13:05:00",
        INSTANT.replace(tzinfo=None),
        "2026-11-23",
        "2026-11-23 13:05:00Z",
        "20261123T130500Z",
        "1795957500",
        1795957500,
    ],
)
def test_timestamp_rejects_anything_but_rfc_3339_with_an_offset(value):
    """Naive times, dates, other ISO forms and epochs are errors."""
    with pytest.raises(ValidationError):
        timestamp.validate_python(value)


@pytest.mark.parametrize(
    ("value", "accepted"),
    [
        ("0001-01-01T00:00:00+05:00", False),
        ("0026-12-23T10:00:00Z", False),
        ("0999-12-31T23:59:59Z", False),
        ("1000-01-01T00:00:00+00:01", False),
        ("1000-01-01T00:00:00Z", True),
        ("9998-12-31T23:59:59Z", True),
        ("9999-01-01T00:00:00+00:01", True),
        ("9999-01-01T00:00:00Z", False),
        ("9999-12-31T23:59:59-05:00", False),
    ],
)
def test_timestamp_rejects_a_year_cra_clock_cannot_compute_with(
    value, accepted
):
    """The UTC year counts; an offset at either end is no crash."""
    for given in (value, datetime.fromisoformat(value)):
        if accepted:
            assert timestamp.validate_python(given) == datetime.fromisoformat(
                value
            )
        else:
            with pytest.raises(ValidationError, match="between 1000 and 9998"):
                timestamp.validate_python(given)


def test_timestamp_is_written_in_utc_with_z():
    """Output timestamps are RFC 3339 in UTC, with ``Z``."""
    parsed = timestamp.validate_python("2026-11-23T14:05:00+01:00")
    assert timestamp.dump_json(parsed) == b'"2026-11-23T13:05:00Z"'


@pytest.mark.parametrize("empty", [None, "", "  ", "\n\t\N{NO-BREAK SPACE}"])
def test_an_empty_value_is_a_missing_value(empty):
    """A blank YAML value, no text or only spaces means not provided."""
    source = Source.model_validate({"type": "manual", "reference": empty})
    assert source.reference is None


def test_an_unknown_field_is_an_error():
    """Case files are evidence: a field the contract lacks is an error."""
    with pytest.raises(ValidationError, match="Extra inputs"):
        Source.model_validate({"type": "manual", "url": "x"})


def test_absent_fields_are_left_out_of_the_output():
    """The contract has no null: absent fields are not written."""
    assert Source(type="manual").model_dump(mode="json") == {"type": "manual"}
