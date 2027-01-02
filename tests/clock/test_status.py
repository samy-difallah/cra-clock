"""Tests of the case status: deadlines, states, flags and sort order."""

from datetime import UTC, datetime, timedelta

import pytest

from cra_clock import compute_status
from cra_clock.clock import DUE_SOON, status_document
from cra_clock.models import Decision, Flag, RuleId, State

SECOND = timedelta(seconds=1)
NOW = datetime(2026, 11, 23, 14, 0, tzinfo=UTC)
FIX = {"type": "fix_available", "at": "2026-11-25T09:00:00Z"}
EARLY_WARNING = {
    "type": "filed",
    "report": "early_warning",
    "at": "2026-11-24T10:00:00Z",
}
NOTIFICATION = {
    "type": "filed",
    "report": "notification",
    "at": "2027-01-31T10:00:00Z",
}
REPORTED = {
    "type": "decision",
    "at": "2026-11-23T15:00:00Z",
    "reported": True,
    "rationale": "Exploited in the wild.",
}
NOT_REPORTED = {**REPORTED, "reported": False, "rationale": "Not exploited."}
FINAL_REPORT_DETAILS = {
    "measures_taken": "Patched the update service.",
    "user_measures": "Update to 2.1.1.",
    "update_details": "Signature check restored.",
    "severity": "Critical.",
    "impact": "Remote code execution.",
}

# Each rule, the events recording its trigger, and its due time; the
# incident's month ends on 28 February from a notification filed on 31
# January, and an hour earlier in UTC when summer time starts within it.
RULES = [
    ("vulnerability", (), 0, datetime(2026, 11, 24, 13, 5, tzinfo=UTC)),
    ("incident", (), 1, datetime(2026, 11, 26, 13, 5, tzinfo=UTC)),
    ("vulnerability", (FIX,), 2, datetime(2026, 12, 9, 9, 0, tzinfo=UTC)),
    (
        "incident",
        (EARLY_WARNING, NOTIFICATION),
        2,
        datetime(2027, 2, 28, 10, 0, tzinfo=UTC),
    ),
    (
        "incident",
        (EARLY_WARNING, {**NOTIFICATION, "at": "2027-03-10T14:00:00+01:00"}),
        2,
        datetime(2027, 4, 10, 12, 0, tzinfo=UTC),
    ),
]
REPORTS = ("early_warning", "notification", "final_report")


def _filed(report, at):
    """Build a ``filed`` event of a report at a time."""
    return {"type": "filed", "report": report, "at": at.isoformat()}


@pytest.mark.parametrize(("kind", "events", "index", "due"), RULES)
@pytest.mark.parametrize(
    ("offset", "state", "remaining"),
    [
        (-DUE_SOON - SECOND, State.OPEN, 6 * 3600 + 1),
        (-DUE_SOON, State.OPEN, 6 * 3600),
        (-DUE_SOON + SECOND, State.DUE_SOON, 6 * 3600 - 1),
        (-SECOND, State.DUE_SOON, 1),
        (timedelta(0), State.DUE_SOON, 0),
        (SECOND / 2, State.OVERDUE, -1),
        (SECOND, State.OVERDUE, -1),
    ],
)
def test_each_deadline_changes_state_at_its_edges(
    make_folder, kind, events, index, due, offset, state, remaining
):
    """Open, due soon from DUE_SOON before, overdue strictly after."""
    deadline = compute_status(
        make_folder(kind, *events), due + offset
    ).deadlines[index]
    assert deadline.due_at == due
    assert deadline.state is state
    assert deadline.remaining_seconds == remaining
    assert deadline.filed_at is None


@pytest.mark.parametrize(("kind", "events", "index", "due"), RULES)
@pytest.mark.parametrize(
    ("offset", "state"),
    [
        (-SECOND, State.FILED_ON_TIME),
        (timedelta(0), State.FILED_ON_TIME),
        (SECOND, State.FILED_LATE),
    ],
)
def test_a_report_filed_at_due_at_is_on_time(
    make_folder, kind, events, index, due, offset, state
):
    """Filed late only strictly after due_at; no remaining time."""
    filed = _filed(REPORTS[index], due + offset)
    status = compute_status(
        make_folder(kind, *events, filed), due + timedelta(days=60)
    )
    deadline = status.deadlines[index]
    assert deadline.state is state
    assert deadline.filed_at == due + offset
    assert deadline.remaining_seconds is None


@pytest.mark.parametrize("kind", ["vulnerability", "incident"])
def test_the_last_time_accepted_still_has_its_deadlines(make_folder, kind):
    """A deadline may fall after the years a recorded time is held to."""
    last = {
        "at": "9998-12-31T23:59:59Z",
        "recorded_at": "9998-12-31T23:59:59Z",
    }
    trigger = [
        {**EARLY_WARNING, **last},
        {**NOTIFICATION, **last},
    ]
    if kind == "vulnerability":
        trigger = [{**FIX, **last}]
    folder = make_folder(kind, *trigger, aware_at=last["at"])
    deadlines = compute_status(folder, NOW).deadlines
    assert [d.due_at.year for d in deadlines] == [9999] * 3


def test_a_bare_case_waits_for_its_final_report_trigger(make_folder):
    """No due time is assumed while the trigger is not recorded."""
    status = compute_status(make_folder("vulnerability"), NOW)
    assert [d.state for d in status.deadlines] == [
        State.OPEN,
        State.OPEN,
        State.WAITING,
    ]
    waiting = status.deadlines[2].model_dump(mode="json")
    assert waiting == {
        "rule_id": "final_report.vulnerability.14d",
        "report": "final_report",
        "trigger": "fix_available",
        "state": "waiting",
        "missing": ["16", "17", "v22", "v23", "v24", "v25"],
    }
    assert status.next is RuleId.EARLY_WARNING_24H
    assert status.decision is None
    assert status.flags == [Flag.DECISION_MISSING, Flag.FIELDS_MISSING]


def test_a_report_filed_before_its_trigger_stays_waiting(make_folder):
    """Without due_at nothing shows it was on time; the fix is flagged."""
    early = _filed("early_warning", datetime(2026, 11, 24, tzinfo=UTC))
    notification = _filed("notification", datetime(2026, 11, 25, tzinfo=UTC))
    final = _filed("final_report", datetime(2026, 11, 26, tzinfo=UTC))
    status = compute_status(
        make_folder("vulnerability", REPORTED, early, notification, final),
        datetime(2026, 11, 27, tzinfo=UTC),
    )
    deadline = status.deadlines[2]
    assert deadline.state is State.WAITING
    assert deadline.filed_at == datetime(2026, 11, 26, tzinfo=UTC)
    assert deadline.due_at is None
    assert status.next is None
    assert status.flags == [Flag.FIX_NOT_RECORDED]


def test_a_late_early_warning_does_not_move_the_notification(make_folder):
    """Each deadline runs from its own trigger."""
    late = _filed("early_warning", datetime(2026, 11, 25, tzinfo=UTC))
    status = compute_status(
        make_folder("incident", late), datetime(2026, 11, 25, 12, tzinfo=UTC)
    )
    early, notification, final = status.deadlines
    assert early.state is State.FILED_LATE
    assert notification.due_at == datetime(2026, 11, 26, 13, 5, tzinfo=UTC)
    assert notification.state is State.OPEN
    assert final.state is State.WAITING
    assert status.next is RuleId.NOTIFICATION_72H
    assert Flag.FILED_LATE in status.flags


def test_not_reported_stops_every_unfiled_deadline(make_folder):
    """Unfiled deadlines are not required; filed ones keep their state."""
    early = _filed("early_warning", datetime(2026, 11, 24, tzinfo=UTC))
    status = compute_status(
        make_folder("vulnerability", early, NOT_REPORTED),
        datetime(2026, 12, 31, tzinfo=UTC),
    )
    assert status.decision is Decision.NOT_REPORTED
    assert [d.state for d in status.deadlines] == [
        State.FILED_ON_TIME,
        State.NOT_REQUIRED,
        State.NOT_REQUIRED,
    ]
    notification = status.deadlines[1]
    assert notification.due_at == datetime(2026, 11, 26, 13, 5, tzinfo=UTC)
    assert notification.remaining_seconds is None
    assert status.next is None
    assert status.flags == []


def test_the_latest_unretracted_facts_win(make_folder):
    """Retracting the latest decision brings the earlier one back."""
    status = compute_status(
        make_folder(
            "vulnerability",
            NOT_REPORTED,
            REPORTED,
            FIX,
            {"type": "retracted", "at": "2026-11-26T00:00:00Z", "retracts": 3},
            {"type": "retracted", "at": "2026-11-26T00:00:00Z", "retracts": 4},
        ),
        NOW,
    )
    assert status.decision is Decision.NOT_REPORTED
    assert status.deadlines[2].trigger_at is None
    assert Flag.DECISION_MISSING not in status.flags


@pytest.mark.parametrize(
    ("offset", "expected"),
    [
        (-SECOND, Decision.REPORTED),
        (0 * SECOND, Decision.NOT_REPORTED),
        (SECOND, Decision.NOT_REPORTED),
    ],
)
def test_the_most_recent_decision_wins(make_folder, offset, expected):
    """An older decision recorded afterwards changes nothing."""
    at = datetime.fromisoformat(REPORTED["at"]) + offset
    recorded_last = {**NOT_REPORTED, "at": at.isoformat()}
    status = compute_status(
        make_folder("vulnerability", REPORTED, recorded_last), NOW
    )
    assert status.decision is expected


@pytest.mark.parametrize("reverse", [False, True])
@pytest.mark.parametrize(
    ("kind", "before", "event"),
    [
        ("vulnerability", (), FIX),
        ("incident", (EARLY_WARNING,), NOTIFICATION),
    ],
)
def test_a_repeated_trigger_never_moves_a_deadline_later(
    make_folder, kind, before, event, reverse
):
    """The earliest time counts, in whichever order they were recorded."""
    first = datetime.fromisoformat(event["at"])
    later = {**event, "at": (first + SECOND).isoformat()}
    repeats = [later, event] if reverse else [event, later]
    once = compute_status(make_folder(kind, *before, event), NOW)
    twice = compute_status(make_folder(kind, *before, *repeats), NOW)
    assert twice.deadlines == once.deadlines
    assert twice.deadlines[2].trigger_at == first


def test_fields_missing_follows_the_next_report_to_file(make_folder):
    """Even a waiting final report raises it; a complete one does not."""
    early = _filed("early_warning", datetime(2026, 11, 24, tzinfo=UTC))
    notification = _filed("notification", datetime(2026, 11, 25, tzinfo=UTC))
    filed = make_folder(
        "vulnerability",
        REPORTED,
        early,
        notification,
    )
    status = compute_status(filed, datetime(2026, 11, 26, tzinfo=UTC))
    assert status.flags == [Flag.FIX_NOT_RECORDED, Flag.FIELDS_MISSING]
    complete = make_folder(
        "vulnerability",
        REPORTED,
        early,
        notification,
        FIX,
        details=FINAL_REPORT_DETAILS,
    )
    status = compute_status(complete, datetime(2026, 11, 26, tzinfo=UTC))
    assert status.deadlines[2].missing == []
    assert status.next is RuleId.FINAL_REPORT_VULNERABILITY_14D
    assert status.flags == []


def test_cases_are_sorted_overdue_first_then_by_next_due(make_folder):
    """Overdue, then the soonest next deadline, then none; ties by ID."""
    now = datetime(2026, 11, 25, tzinfo=UTC)
    early = _filed("early_warning", datetime(2026, 11, 24, tzinfo=UTC))
    notification = _filed("notification", datetime(2026, 11, 24, tzinfo=UTC))

    def status(case_id, *events, aware_at="2026-11-23T13:05:00Z"):
        """Compute the status of one case of the set."""
        folder = make_folder("vulnerability", *events, aware_at=aware_at)
        folder.case.id = case_id
        return compute_status(folder, now)

    statuses = [
        status("2026-0005", NOT_REPORTED),
        status("2026-0004", aware_at="2026-11-24T20:00:00Z"),
        status("2026-0003", early),
        status("2026-0002"),
        status("2026-0001", early, notification, FIX),
        status("2026-0006"),
    ]
    document = status_document(statuses, now)
    assert [c.case_id for c in document.cases] == [
        "2026-0002",
        "2026-0006",
        "2026-0004",
        "2026-0003",
        "2026-0001",
        "2026-0005",
    ]
    assert document.generated_at == now
