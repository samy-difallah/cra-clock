"""The status of a case at a given time: deadlines, states and flags."""

from datetime import datetime, timedelta

from cra_clock.case import CaseFolder, earliest, latest
from cra_clock.clock.rules import DUE_SOON, RULES, Rule
from cra_clock.models import (
    CRA_CLOCK_VERSION,
    SCHEMA_VERSION,
    CaseStatus,
    Deadline,
    Decision,
    DecisionEvent,
    Event,
    FiledEvent,
    FixAvailableEvent,
    Flag,
    Kind,
    Report,
    State,
    StatusDocument,
    Trigger,
)
from cra_clock.reports import build_draft

RUNNING = (State.OPEN, State.DUE_SOON, State.OVERDUE)
_SECOND = timedelta(seconds=1)


def compute_status(folder: CaseFolder, now: datetime) -> CaseStatus:
    """Compute every deadline of a case and its flags at ``now``.

    Args:
        folder: The case, as loaded by ``load_case``.
        now: The time the status is computed at.

    Returns:
        The status of the case, deadlines in report order.
    """
    decision_event = latest(
        folder.events, lambda e: isinstance(e, DecisionEvent)
    )
    decision = None
    if isinstance(decision_event, DecisionEvent):
        decision = (
            Decision.REPORTED
            if decision_event.reported
            else Decision.NOT_REPORTED
        )
    deadlines = [
        _deadline(folder, rule, decision, now)
        for rule in RULES[folder.case.kind]
    ]
    return CaseStatus(
        case_id=folder.case.id,
        kind=folder.case.kind,
        title=folder.case.title,
        aware_at=folder.case.aware_at,
        decision=decision,
        deadlines=deadlines,
        next=next((d.rule_id for d in deadlines if d.state in RUNNING), None),
        flags=_flags(folder.case.kind, decision, deadlines),
    )


def status_document(
    statuses: list[CaseStatus], now: datetime
) -> StatusDocument:
    """Gather case statuses into one document, in the order of §4.

    Args:
        statuses: The status of each case, computed at ``now``.
        now: The ``generated_at`` of the document.

    Returns:
        The document: cases with an overdue deadline first, then by the
        due time of their next deadline, then those without one; ties by
        case ID.
    """

    def order(status: CaseStatus) -> tuple[object, ...]:
        """Rank a case as §4 sorts them."""
        due = next(
            (d.due_at for d in status.deadlines if d.rule_id == status.next),
            None,
        )
        overdue = any(d.state is State.OVERDUE for d in status.deadlines)
        return (not overdue, (1,) if due is None else (0, due), status.case_id)

    return StatusDocument(
        schema_version=SCHEMA_VERSION,
        generated_at=now,
        cra_clock_version=CRA_CLOCK_VERSION,
        cases=sorted(statuses, key=order),
    )


def _deadline(
    folder: CaseFolder,
    rule: Rule,
    decision: Decision | None,
    now: datetime,
) -> Deadline:
    """Compute one deadline from the recorded facts only.

    Args:
        folder: The case.
        rule: The rule of the deadline.
        decision: The recorded decision, ``None`` when there is none.
        now: The time the status is computed at.

    Returns:
        The deadline, its times absent while its trigger is not recorded.
    """
    trigger_at = _trigger_at(folder, rule.trigger)
    due_at = None if trigger_at is None else rule.due(trigger_at)
    filed = _filed(folder.events, rule.report)
    filed_at = None if filed is None else filed.at
    if filed_at is None and decision is Decision.NOT_REPORTED:
        state = State.NOT_REQUIRED
    elif due_at is None:
        state = State.WAITING
    elif filed_at is not None:
        state = State.FILED_ON_TIME if filed_at <= due_at else State.FILED_LATE
    elif now > due_at:
        state = State.OVERDUE
    elif now > due_at - DUE_SOON:
        state = State.DUE_SOON
    else:
        state = State.OPEN
    return Deadline(
        rule_id=rule.rule_id,
        report=rule.report,
        trigger=rule.trigger,
        trigger_at=trigger_at,
        due_at=due_at,
        state=state,
        # Rounded down, so that any time past due_at counts as negative.
        remaining_seconds=(
            (due_at - now) // _SECOND
            if due_at is not None and state in RUNNING
            else None
        ),
        filed_at=filed_at,
        missing=build_draft(folder, rule.report, now).missing,
    )


def _trigger_at(folder: CaseFolder, trigger: Trigger) -> datetime | None:
    """Find when a deadline's trigger happened, if it is recorded.

    Args:
        folder: The case.
        trigger: The trigger of the deadline.

    Returns:
        Its time, or ``None`` when the fact is not recorded.
    """
    if trigger is Trigger.AWARE_AT:
        return folder.case.aware_at
    if trigger is Trigger.FIX_AVAILABLE:
        event = earliest(
            folder.events, lambda e: isinstance(e, FixAvailableEvent)
        )
    else:
        event = _filed(folder.events, Report.NOTIFICATION)
    return None if event is None else event.at


def _filed(events: list[Event], report: Report) -> Event | None:
    """Find the filing of a report that wins.

    Args:
        events: The timeline.
        report: The report.

    Returns:
        The earliest ``filed`` event of that report not retracted.
    """
    return earliest(
        events, lambda e: isinstance(e, FiledEvent) and e.report is report
    )


def _flags(
    kind: Kind, decision: Decision | None, deadlines: list[Deadline]
) -> list[Flag]:
    """List what the case still lacks, in the order of §4.

    Args:
        kind: The kind of the case.
        decision: The recorded decision, ``None`` when there is none.
        deadlines: Its deadlines, in report order.

    Returns:
        The flags raised.
    """
    _, notification, final_report = deadlines
    to_file = next(
        (
            d
            for d in deadlines
            if d.filed_at is None and d.state is not State.NOT_REQUIRED
        ),
        None,
    )
    raised = {
        Flag.DECISION_MISSING: decision is None,
        Flag.FIX_NOT_RECORDED: kind is Kind.VULNERABILITY
        and notification.filed_at is not None
        and final_report.trigger_at is None,
        Flag.FIELDS_MISSING: to_file is not None and bool(to_file.missing),
        Flag.FILED_LATE: any(d.state is State.FILED_LATE for d in deadlines),
    }
    return [flag for flag in Flag if raised[flag]]
