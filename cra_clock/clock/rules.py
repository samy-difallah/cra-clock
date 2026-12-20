"""The deadline rules of §4 of the design: trigger and period of each."""

import calendar
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime, timedelta

from cra_clock.models import Kind, Report, RuleId, Trigger

# Periods of Article 14(2) and 14(4) of the CRA; changing one is a
# breaking change of the clock, called out in the changelog:
# https://eur-lex.europa.eu/eli/reg/2024/2847/oj
EARLY_WARNING_PERIOD = timedelta(hours=24)
NOTIFICATION_PERIOD = timedelta(hours=72)
FINAL_REPORT_VULNERABILITY_PERIOD = timedelta(days=14)
FINAL_REPORT_INCIDENT_MONTHS = 1
# Provisional in §4 of the design: when an open deadline is due soon.
DUE_SOON = timedelta(hours=6)

MONTHS_PER_YEAR = 12


def add_months(start: datetime, months: int) -> datetime:
    """Add calendar months, clamped to the last day of a shorter month.

    Dates are those of ``start``'s zone, UTC for every stored timestamp.

    Args:
        start: The trigger instant.
        months: How many calendar months to add.

    Returns:
        The same time of day on the same date ``months`` later, or on
        that month's last day when the date does not exist.
    """
    index = start.month - 1 + months
    year = start.year + index // MONTHS_PER_YEAR
    month = index % MONTHS_PER_YEAR + 1
    day = min(start.day, calendar.monthrange(year, month)[1])
    return start.replace(year=year, month=month, day=day)


@dataclass(frozen=True)
class Rule:
    """One deadline rule: the report it times, its trigger, its period."""

    rule_id: RuleId
    report: Report
    trigger: Trigger
    due: Callable[[datetime], datetime]


_EARLY_WARNING = Rule(
    RuleId.EARLY_WARNING_24H,
    Report.EARLY_WARNING,
    Trigger.AWARE_AT,
    lambda at: at + EARLY_WARNING_PERIOD,
)
_NOTIFICATION = Rule(
    RuleId.NOTIFICATION_72H,
    Report.NOTIFICATION,
    Trigger.AWARE_AT,
    lambda at: at + NOTIFICATION_PERIOD,
)

# In report order, the order deadlines are listed in.
RULES: dict[Kind, tuple[Rule, ...]] = {
    Kind.VULNERABILITY: (
        _EARLY_WARNING,
        _NOTIFICATION,
        Rule(
            RuleId.FINAL_REPORT_VULNERABILITY_14D,
            Report.FINAL_REPORT,
            Trigger.FIX_AVAILABLE,
            lambda at: at + FINAL_REPORT_VULNERABILITY_PERIOD,
        ),
    ),
    Kind.INCIDENT: (
        _EARLY_WARNING,
        _NOTIFICATION,
        Rule(
            RuleId.FINAL_REPORT_INCIDENT_1M,
            Report.FINAL_REPORT,
            Trigger.NOTIFICATION_FILED,
            lambda at: add_months(at, FINAL_REPORT_INCIDENT_MONTHS),
        ),
    ),
}
