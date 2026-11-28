"""Tests of the status document model."""

import pytest
from pydantic import ValidationError

from cra_clock.models import Flag, RuleId, State, StatusDocument

WAITING = {
    "rule_id": "final_report.vulnerability.14d",
    "report": "final_report",
    "trigger": "fix_available",
    "state": "waiting",
    "missing": ["16", "17"],
}
OVERDUE = {
    "rule_id": "early_warning.24h",
    "report": "early_warning",
    "trigger": "aware_at",
    "trigger_at": "2026-11-23T13:05:00Z",
    "due_at": "2026-11-24T13:05:00Z",
    "state": "overdue",
    "remaining_seconds": -3600,
    "missing": [],
}
DOCUMENT = {
    "schema_version": "0.1.0",
    "generated_at": "2026-11-24T14:05:00Z",
    "cra_clock_version": "0.1.0",
    "cases": [
        {
            "case_id": "2026-0001",
            "kind": "vulnerability",
            "title": "Remote code execution in the update service",
            "aware_at": "2026-11-23T13:05:00Z",
            "deadlines": [OVERDUE, WAITING],
            "next": "early_warning.24h",
            "flags": ["decision_missing"],
        }
    ],
}


def test_a_status_document_round_trips_in_json():
    """Absent times and decision stay absent; negatives are kept."""
    document = StatusDocument.model_validate(DOCUMENT)
    assert document.model_dump(mode="json") == DOCUMENT
    json = document.model_dump_json()
    assert "null" not in json
    assert StatusDocument.model_validate_json(json) == document


def test_rule_ids_are_those_of_the_design():
    """The four rules of §4, with their published IDs."""
    assert [rule.value for rule in RuleId] == [
        "early_warning.24h",
        "notification.72h",
        "final_report.vulnerability.14d",
        "final_report.incident.1m",
    ]


def test_flags_are_listed_in_the_design_order():
    """Flags are output in this order, so the enum keeps it."""
    assert [flag.value for flag in Flag] == [
        "decision_missing",
        "fix_not_recorded",
        "fields_missing",
        "filed_late",
    ]


def test_states_are_those_of_the_design():
    """The seven deadline states of §4."""
    assert {state.value for state in State} == {
        "waiting",
        "open",
        "due_soon",
        "overdue",
        "filed_on_time",
        "filed_late",
        "not_required",
    }


@pytest.mark.parametrize("seconds", [1.5, "60"])
def test_remaining_seconds_is_a_whole_number(seconds):
    """Seconds are output as integers."""
    deadline = OVERDUE | {"remaining_seconds": seconds}
    case = DOCUMENT["cases"][0] | {"deadlines": [deadline]}
    with pytest.raises(ValidationError, match="remaining_seconds"):
        StatusDocument.model_validate(DOCUMENT | {"cases": [case]})
