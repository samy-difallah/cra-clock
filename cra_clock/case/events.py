"""The rules of the case timeline, checked on every line appended."""

from collections.abc import Callable
from datetime import datetime

from cra_clock.case.problems import rfc3339
from cra_clock.models import (
    Event,
    EventType,
    FiledEvent,
    FixAvailableEvent,
    Kind,
    OpenedEvent,
    Report,
    RetractedEvent,
)

# The SRP takes the reports in this order only (§3 of the design).
FILING_ORDER = {
    Report.NOTIFICATION: Report.EARLY_WARNING,
    Report.FINAL_REPORT: Report.NOTIFICATION,
}
NOT_RETRACTABLE = (EventType.OPENED, EventType.RETRACTED)
RECORDED_ONCE = (EventType.FIX_AVAILABLE, EventType.FILED)


def retracted_seqs(events: list[Event]) -> set[int]:
    """Find the events cancelled by a ``retracted`` event.

    Args:
        events: The timeline.

    Returns:
        The ``seq`` of every retracted event.
    """
    return {e.retracts for e in events if isinstance(e, RetractedEvent)}


def _not_retracted(
    events: list[Event], match: Callable[[Event], bool]
) -> list[Event]:
    """List the matching events that still count, in file order.

    Args:
        events: The timeline.
        match: Whether an event records the fact looked for.

    Returns:
        The matching events not retracted.
    """
    retracted = retracted_seqs(events)
    return [e for e in events if match(e) and e.seq not in retracted]


def latest(
    events: list[Event], match: Callable[[Event], bool]
) -> Event | None:
    """Find the decision that wins: the most recent not retracted.

    Facts may be recorded afterwards, so the date of the decision counts,
    not its place in the timeline (§3 of the design).

    Args:
        events: The timeline.
        match: Whether an event records the fact looked for.

    Returns:
        The event with the latest ``at``, the last recorded of those with
        the same one, or ``None`` when the fact is not recorded.
    """
    return max(
        _not_retracted(events, match),
        key=lambda e: (e.at, e.seq),
        default=None,
    )


def earliest(
    events: list[Event], match: Callable[[Event], bool]
) -> Event | None:
    """Find the fix or filing that wins: the earliest not retracted.

    Timelines written before 0.1.4 may repeat such a fact; a later one
    must never extend a deadline (§3 of the design).

    Args:
        events: The timeline.
        match: Whether an event records the fact looked for.

    Returns:
        The event with the earliest ``at``, or ``None`` when the fact is
        not recorded.
    """
    return min(_not_retracted(events, match), key=lambda e: e.at, default=None)


def repeated_fact(
    events: list[Event], event_type: EventType, report: Report | None
) -> Event | None:
    """Find the event that already records a fix or a filing.

    Checked when an event is recorded, never on load: a timeline that
    already repeats a fact must stay readable, to be retracted.

    Args:
        events: The timeline.
        event_type: The type of the event to record.
        report: Its report, for a ``filed`` event.

    Returns:
        The event to retract first, or ``None`` when there is none; a
        decision may always be taken again.
    """
    if event_type not in RECORDED_ONCE:
        return None
    return earliest(
        events,
        lambda e: (
            e.type == event_type and getattr(e, "report", None) == report
        ),
    )


def misordered_filing(
    events: list[Event], report: Report, at: datetime
) -> Event | None:
    """Find the filing of another report that contradicts a filing date.

    Later reports count too: a report may be filed again in the timeline
    after them, once its first filing is retracted.

    Args:
        events: The timeline.
        report: The report to record as filed.
        at: When it was filed.

    Returns:
        The filing of the report it follows when dated after ``at``, or
        that of a later report when dated before ``at``; ``None`` when
        the dates are in order.
    """
    needed = FILING_ORDER.get(report)
    earlier = needed and repeated_fact(events, EventType.FILED, needed)
    if earlier and at < earlier.at:
        return earlier
    reports = list(Report)
    for following in reports[reports.index(report) + 1 :]:
        later = repeated_fact(events, EventType.FILED, following)
        if later and at > later.at:
            return later
    return None


def check_filing_date(
    aware_at: datetime, previous: list[Event], event: Event
) -> str | None:
    """Check that a report is dated in the order of the filings.

    Checked when an event is recorded, never on load, as
    ``repeated_fact``. A fix may be older than ``aware_at``: exploitation
    is sometimes found after the fix.

    Args:
        aware_at: When the manufacturer became aware.
        previous: The events before it, in order.
        event: The event to record.

    Returns:
        Why the event is rejected, or ``None`` when it is accepted.
    """
    if not isinstance(event, FiledEvent):
        return None
    refused = f"{event.report} cannot be filed"
    if event.at < aware_at:
        return f"{refused} before aware_at, {rfc3339(aware_at)}"
    other = misordered_filing(previous, event.report, event.at)
    if other is None:
        return None
    side = "before" if event.at < other.at else "after"
    when = f"filed {rfc3339(other.at)} as event {other.seq}"
    return f"{refused} {side} {other.report}, {when}"


def check_event(
    kind: Kind | None, previous: list[Event], event: Event
) -> str | None:
    """Check one event against the timeline it is appended to.

    Args:
        kind: The kind of the case, or ``None`` when ``case.yaml`` could
            not be read; the rules that depend on it are then skipped.
        previous: The events before it, in order.
        event: The event appended.

    Returns:
        Why the event is rejected, or ``None`` when it is accepted.
    """
    if not previous and not isinstance(event, OpenedEvent):
        return "the first event must be opened"
    if previous and isinstance(event, OpenedEvent):
        return "a case is opened only once"
    if isinstance(event, FixAvailableEvent) and kind is Kind.INCIDENT:
        return "fix_available is accepted only on vulnerability cases"
    retracted = retracted_seqs(previous)
    if isinstance(event, FiledEvent) and event.report in FILING_ORDER:
        needed = FILING_ORDER[event.report]
        if not any(
            isinstance(e, FiledEvent)
            and e.report is needed
            and e.seq not in retracted
            for e in previous
        ):
            return f"{event.report} cannot be filed before {needed}"
    if isinstance(event, RetractedEvent):
        target = next((e for e in previous if e.seq == event.retracts), None)
        if target is None:
            return f"no event {event.retracts} to retract"
        if target.type in NOT_RETRACTABLE:
            return f"{target.type} events cannot be retracted"
        if target.seq in retracted:
            return f"event {target.seq} is already retracted"
    return None
