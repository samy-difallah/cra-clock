"""Tests of recording events and of the timeline rules."""

from datetime import timedelta

import pytest

from cra_clock.case import EVENTS_FILE, CaseError, load_case, record_event
from cra_clock.models import DecisionEvent, Report


def _filed(report, at):
    """Return the fields of a ``filed`` event."""
    return {"type": "filed", "report": report, "at": at}


def _rejected(folder, event, now, message):
    """Check that the event is rejected and nothing is written."""
    before = (folder.path / EVENTS_FILE).read_bytes()
    count = len(folder.events)
    with pytest.raises(CaseError, match=message):
        record_event(folder, event, now)
    assert (folder.path / EVENTS_FILE).read_bytes() == before
    assert len(folder.events) == count


def test_a_full_timeline_is_recorded_in_order(vulnerability, now):
    """Each event gets the next seq and ``now``; the file reads back."""
    events = [
        {"type": "decision", "reported": True, "rationale": "Exploited."},
        _filed("early_warning", now),
        {"type": "fix_available", "at": now - timedelta(hours=1)},
        _filed("notification", now),
        _filed("final_report", now),
    ]
    for seq, fields in enumerate(events, start=2):
        event = record_event(vulnerability, {"at": now} | fields, now)
        assert (event.seq, event.recorded_at) == (seq, now)
    assert isinstance(vulnerability.events[1], DecisionEvent)
    assert load_case(vulnerability.path) == vulnerability
    lines = (vulnerability.path / EVENTS_FILE).read_text().splitlines()
    assert len(lines) == len(events) + 1


def test_unicode_line_separators_stay_inside_their_line(vulnerability, now):
    """U+2028 in a rationale is text, not a line break."""
    rationale = "Exploited\N{LINE SEPARATOR}in the wild."
    record_event(
        vulnerability,
        {
            "type": "decision",
            "reported": True,
            "rationale": rationale,
            "at": now,
        },
        now,
    )
    assert load_case(vulnerability.path).events[1].rationale == rationale


@pytest.mark.parametrize("offset", [timedelta(0), timedelta(seconds=-1)])
def test_at_may_be_now_or_earlier(vulnerability, now, offset):
    """A fact is recorded when or after it happens."""
    record_event(vulnerability, _filed("early_warning", now + offset), now)


def test_at_after_now_is_rejected(vulnerability, now):
    """A fact cannot be recorded a second before it happens."""
    later = now + timedelta(seconds=1)
    _rejected(
        vulnerability, _filed("early_warning", later), now, "recorded_at"
    )


@pytest.mark.parametrize("key", ["seq", "recorded_at"])
def test_seq_and_recorded_at_are_set_by_cra_clock(vulnerability, now, key):
    """The caller cannot choose the position or the recording time."""
    event = _filed("early_warning", now) | {key: 9}
    _rejected(vulnerability, event, now, "set by cra-clock")


def test_a_case_is_opened_only_once(vulnerability, now):
    """``opened`` comes from ``open_case``, never from ``record_event``."""
    _rejected(
        vulnerability,
        {"type": "opened", "at": now},
        now,
        "a case is opened only once",
    )


def test_fix_available_is_rejected_on_an_incident(incident, now):
    """Only vulnerability cases have a fix to record."""
    _rejected(
        incident,
        {"type": "fix_available", "at": now},
        now,
        "only on vulnerability cases",
    )


@pytest.mark.parametrize(
    ("filed", "report", "message"),
    [
        ([], "notification", "notification cannot be filed before early"),
        (["early_warning"], "final_report", "final_report cannot be filed"),
    ],
)
def test_reports_are_filed_in_the_srp_order(
    incident, now, filed, report, message
):
    """The notification needs an early warning, the final report both."""
    for earlier in filed:
        record_event(incident, _filed(earlier, now), now)
    _rejected(incident, _filed(report, now), now, message)


@pytest.mark.parametrize(
    ("event", "message"),
    [
        ({"type": "fix_available"}, "fix_available is already recorded"),
        (_filed("early_warning", None), "early_warning is already filed"),
        (_filed("notification", None), "notification is already filed"),
    ],
)
def test_a_fix_or_a_filing_is_recorded_once(
    vulnerability, now, event, message
):
    """A repeat is refused until the earlier event is retracted."""
    for earlier in (
        _filed("early_warning", now),
        _filed("notification", now),
        {"type": "fix_available", "at": now},
    ):
        record_event(vulnerability, earlier, now)
    event = event | {"at": now}
    _rejected(vulnerability, event, now, f"{message}, as event")
    seq = next(
        e.seq
        for e in vulnerability.events
        if e.type == event["type"]
        and getattr(e, "report", None) == event.get("report")
    )
    record_event(
        vulnerability, {"type": "retracted", "retracts": seq, "at": now}, now
    )
    assert record_event(vulnerability, event, now) in vulnerability.events


SECOND = timedelta(seconds=1)


@pytest.mark.parametrize("offset", [timedelta(0), SECOND])
def test_a_report_may_be_filed_from_awareness_on(incident, now, offset):
    """At ``aware_at`` or a second after; the next one at the same time."""
    at = incident.case.aware_at + offset
    for report in Report:
        record_event(incident, _filed(report, at), now)
    assert load_case(incident.path) == incident


def test_a_filing_before_awareness_is_refused(incident, now):
    """A second before ``aware_at``, there was nothing to report."""
    _rejected(
        incident,
        _filed("early_warning", incident.case.aware_at - SECOND),
        now,
        "early_warning cannot be filed before aware_at, 2026-11-23T10:00:00Z",
    )


def test_a_filing_before_the_report_it_follows_is_refused(incident, now):
    """The SRP's order holds for the dates too, at each step."""
    record_event(incident, _filed("early_warning", now - SECOND), now)
    _rejected(
        incident,
        _filed("notification", now - 2 * SECOND),
        now,
        "before early_warning, filed 2026-11-23T13:59:59Z as event 2",
    )
    record_event(incident, _filed("notification", now), now)
    _rejected(
        incident,
        _filed("final_report", now - SECOND),
        now,
        "before notification, filed 2026-11-23T14:00:00Z as event 3",
    )


def _retract(folder, seq, now):
    """Retract an event of the timeline."""
    record_event(
        folder, {"type": "retracted", "retracts": seq, "at": now}, now
    )


def test_a_refiled_report_is_not_dated_after_the_next_one(incident, now):
    """A later date would move the final report's deadline."""
    final = now - 2 * SECOND
    record_event(incident, _filed("early_warning", final - SECOND), now)
    record_event(incident, _filed("notification", final - SECOND), now)
    record_event(incident, _filed("final_report", final), now)
    _retract(incident, 3, now)
    _rejected(
        incident,
        _filed("notification", final + SECOND),
        now,
        "notification cannot be filed after final_report,"
        " filed 2026-11-23T13:59:58Z as event 4",
    )
    for at in (final, final - SECOND):
        seq = record_event(incident, _filed("notification", at), now).seq
        _retract(incident, seq, now)


def test_a_refiled_report_is_checked_against_every_later_one(incident, now):
    """The notification is retracted too: the final report still counts."""
    final = now - SECOND
    for report in Report:
        record_event(incident, _filed(report, final), now)
    _retract(incident, 3, now)
    _retract(incident, 2, now)
    _rejected(
        incident,
        _filed("early_warning", now),
        now,
        "early_warning cannot be filed after final_report,",
    )
    _retract(incident, 4, now)
    record_event(incident, _filed("early_warning", now), now)


def test_a_fix_may_be_older_than_awareness(vulnerability, now):
    """Exploitation is sometimes found after the fix was released."""
    at = vulnerability.case.aware_at - timedelta(days=30)
    fix = {"type": "fix_available", "at": at}
    assert record_event(vulnerability, fix, now).at == at


def test_a_timeline_with_a_filing_before_awareness_still_loads(incident, now):
    """Files written before 0.1.4 stay valid and can be repaired."""
    record_event(incident, _filed("early_warning", now), now)
    file = incident.path / EVENTS_FILE
    file.write_text(
        file.read_text().replace(
            '"filed","at":"2026-11-23', '"filed","at":"2026-11-22'
        )
    )
    folder = load_case(incident.path)
    assert folder.events[1].at < folder.case.aware_at
    record_event(folder, {"type": "retracted", "retracts": 2, "at": now}, now)


def test_a_rationale_of_spaces_is_refused(incident, now):
    """It gives no reason, so it is a missing one."""
    decision = {"type": "decision", "reported": True, "at": now}
    _rejected(incident, decision | {"rationale": "  "}, now, "rationale")


def test_a_timeline_with_a_rationale_of_spaces_still_loads(incident, now):
    """Files written before 0.1.5 stay valid and can be repaired."""
    decision = {"type": "decision", "reported": True, "at": now}
    record_event(incident, decision | {"rationale": "Triage."}, now)
    file = incident.path / EVENTS_FILE
    file.write_text(file.read_text().replace("Triage.", "  "))
    folder = load_case(incident.path)
    assert folder.events[1].rationale == "  "
    record_event(folder, {"type": "retracted", "retracts": 2, "at": now}, now)


def test_a_decision_may_change(incident, now):
    """A second decision needs no retraction."""
    decision = {"type": "decision", "rationale": "Triage.", "at": now}
    record_event(incident, decision | {"reported": False}, now)
    assert record_event(incident, decision | {"reported": True}, now).reported


def test_a_timeline_that_repeats_a_fact_still_loads(vulnerability, now):
    """Files written before 0.1.4 stay valid and can be repaired."""
    fix = {"type": "fix_available", "at": now}
    record_event(vulnerability, fix, now)
    file = vulnerability.path / EVENTS_FILE
    line = file.read_text().splitlines()[-1]
    with file.open("a") as events:
        events.write(line.replace('"seq":2', '"seq":3') + "\n")
    folder = load_case(vulnerability.path)
    repeat = folder.events[-1].seq
    assert folder.events[repeat - 2].type == folder.events[-1].type
    record_event(
        folder, {"type": "retracted", "retracts": repeat, "at": now}, now
    )


def test_a_retracted_filing_does_not_count(incident, now):
    """After its early warning is retracted, the notification waits."""
    record_event(incident, _filed("early_warning", now), now)
    record_event(
        incident, {"type": "retracted", "retracts": 2, "at": now}, now
    )
    _rejected(incident, _filed("notification", now), now, "cannot be filed")
    record_event(incident, _filed("early_warning", now), now)
    assert record_event(incident, _filed("notification", now), now).report is (
        Report.NOTIFICATION
    )


@pytest.mark.parametrize(
    ("retracts", "message"),
    [
        (1, "opened events cannot be retracted"),
        (3, "retracted events cannot be retracted"),
        (2, "event 2 is already retracted"),
        (4, "retracts must be the seq of an earlier event"),
    ],
)
def test_retractions_follow_the_rule(incident, now, retracts, message):
    """Neither opened nor retracted lines, nor twice the same event."""
    record_event(incident, _filed("early_warning", now), now)
    record_event(
        incident, {"type": "retracted", "retracts": 2, "at": now}, now
    )
    event = {"type": "retracted", "retracts": retracts, "at": now}
    _rejected(incident, event, now, message)


def test_a_retraction_of_a_missing_event_is_reported_on_load(incident, now):
    """A hand-made line cancelling an unreadable event is a problem."""
    with (incident.path / EVENTS_FILE).open("a") as events:
        events.write("{}\n")
        events.write(
            '{"seq":3,"type":"retracted","at":"2026-11-23T14:00:00Z",'
            '"recorded_at":"2026-11-23T14:00:00Z","retracts":2}\n'
        )
    with pytest.raises(CaseError) as error:
        load_case(incident.path)
    assert [(p.line, p.message) for p in error.value.problems][-1] == (
        3,
        "no event 2 to retract",
    )


def _line(seq, kind, **fields):
    """Return one hand-made event line."""
    stamp = '"at":"2026-11-23T14:00:00Z","recorded_at":"2026-11-23T14:00:00Z"'
    extra = "".join(f',"{key}":"{value}"' for key, value in fields.items())
    return f'{{"seq":{seq},"type":"{kind}",{stamp}{extra}}}\n'


@pytest.mark.parametrize(
    ("lines", "problem"),
    [
        (
            [_line(1, "opened"), _line(2, "filed", report="notification")],
            (2, "notification cannot be filed before early_warning"),
        ),
        ([_line(1, "fix_available")], (1, "the first event must be opened")),
        (
            [_line(1, "opened"), _line(2, "opened")],
            (2, "a case is opened only once"),
        ),
    ],
)
def test_the_rules_are_replayed_on_load(incident, lines, problem):
    """A hand-edited timeline breaking a rule is reported at its line."""
    (incident.path / EVENTS_FILE).write_text("".join(lines))
    with pytest.raises(CaseError) as error:
        load_case(incident.path)
    assert [(p.line, p.message) for p in error.value.problems] == [problem]
