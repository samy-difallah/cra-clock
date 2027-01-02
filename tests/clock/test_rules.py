"""Tests of the deadline rules: periods and calendar months."""

from datetime import UTC, datetime, timedelta

import pytest

from cra_clock.clock import (
    EARLY_WARNING_PERIOD,
    FINAL_REPORT_VULNERABILITY_PERIOD,
    NOTIFICATION_PERIOD,
    RULES,
    add_months,
)
from cra_clock.models import Kind, RuleId


def _utc(*args):
    """Build a UTC time."""
    return datetime(*args, tzinfo=UTC)


def test_periods_are_those_of_article_14():
    """24 hours, 72 hours and 14 days, as exact elapsed durations."""
    assert timedelta(hours=24) == EARLY_WARNING_PERIOD
    assert timedelta(hours=72) == NOTIFICATION_PERIOD
    assert timedelta(days=14) == FINAL_REPORT_VULNERABILITY_PERIOD


@pytest.mark.parametrize(
    ("start", "due"),
    [
        (_utc(2027, 1, 31, 10, 30, 15), _utc(2027, 2, 28, 10, 30, 15)),
        (_utc(2028, 1, 31, 10, 30), _utc(2028, 2, 29, 10, 30)),
        (_utc(2028, 2, 29, 10, 30), _utc(2028, 3, 29, 10, 30)),
        (_utc(2027, 4, 30, 23, 59, 59), _utc(2027, 5, 30, 23, 59, 59)),
        (_utc(2027, 3, 31, 0, 0), _utc(2027, 4, 30, 0, 0)),
        (_utc(2026, 12, 31, 8, 0), _utc(2027, 1, 31, 8, 0)),
    ],
)
def test_a_calendar_month_is_clamped_to_the_last_day(start, due):
    """Same date and time a month later, or that month's last day."""
    assert add_months(start, 1) == due


@pytest.mark.parametrize(
    ("filed", "due"),
    [
        # Clocks go forward in between: 14:00 to 14:00 in Paris.
        (_utc(2027, 3, 10, 13, 0), _utc(2027, 4, 10, 12, 0)),
        # Clocks go back in between: the UTC reading is the earliest.
        (_utc(2027, 10, 10, 12, 0), _utc(2027, 11, 10, 12, 0)),
        # No clock change in between: every reading agrees.
        (_utc(2027, 6, 10, 12, 0), _utc(2027, 7, 10, 12, 0)),
        # Already 31 March in Réunion only, so due there on 30 April.
        (_utc(2027, 3, 30, 20, 30), _utc(2027, 4, 29, 20, 30)),
        # Still 28 February in Martinique, so due there on 28 March.
        (_utc(2027, 3, 1, 3, 59, 59), _utc(2027, 3, 29, 3, 59, 59)),
        (_utc(2027, 3, 1, 4, 0), _utc(2027, 4, 1, 3, 0)),
        # 31 January in every zone, clamped to 28 or 29 February.
        (_utc(2027, 1, 31, 12, 0), _utc(2027, 2, 28, 12, 0)),
        (_utc(2028, 1, 31, 12, 0), _utc(2028, 2, 29, 12, 0)),
        # 29 February, then the last day of a 30-day month.
        (_utc(2028, 2, 29, 12, 0), _utc(2028, 3, 29, 11, 0)),
        (_utc(2027, 4, 30, 12, 0), _utc(2027, 5, 30, 12, 0)),
    ],
)
def test_the_incident_month_takes_the_earliest_eu_local_time(filed, due):
    """The month is read in every EU legal time; the earliest wins."""
    computed = RULES[Kind.INCIDENT][2].due(filed)
    assert computed == due
    assert computed.tzinfo is UTC


def test_rules_are_listed_in_report_order():
    """Early warning, notification, then the final report of the kind."""
    assert [r.rule_id for r in RULES[Kind.VULNERABILITY]] == [
        RuleId.EARLY_WARNING_24H,
        RuleId.NOTIFICATION_72H,
        RuleId.FINAL_REPORT_VULNERABILITY_14D,
    ]
    assert [r.rule_id for r in RULES[Kind.INCIDENT]] == [
        RuleId.EARLY_WARNING_24H,
        RuleId.NOTIFICATION_72H,
        RuleId.FINAL_REPORT_INCIDENT_1M,
    ]
