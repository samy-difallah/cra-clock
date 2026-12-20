"""The rules of the case timeline, checked on every line appended."""

from collections.abc import Callable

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


def retracted_seqs(events: list[Event]) -> set[int]:
    """Find the events cancelled by a ``retracted`` event.

    Args:
        events: The timeline.

    Returns:
        The ``seq`` of every retracted event.
    """
    return {e.retracts for e in events if isinstance(e, RetractedEvent)}


def latest(
    events: list[Event], match: Callable[[Event], bool]
) -> Event | None:
    """Find the fact that wins: the latest matching event not retracted.

    Args:
        events: The timeline.
        match: Whether an event records the fact looked for.

    Returns:
        That event, or ``None`` when the fact is not recorded.
    """
    retracted = retracted_seqs(events)
    found = [e for e in events if match(e) and e.seq not in retracted]
    return found[-1] if found else None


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
