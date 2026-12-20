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
