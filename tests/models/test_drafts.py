"""Tests of the report draft model."""

import pytest
from pydantic import ValidationError

from cra_clock.models import ReportDraft

DRAFT = {
    "schema_version": "0.1.0",
    "case_id": "2026-0001",
    "report": "early_warning",
    "kind": "vulnerability",
    "generated_at": "2026-11-23T14:00:00Z",
    "cra_clock_version": "0.1.0",
    "srp_glossary_version": "1.7",
    "fields": [
        {
            "srp_id": "1",
            "name": "Notification type",
            "requirement": "required",
            "value": "vulnerability",
        },
        {"srp_id": "3", "name": "Summary", "requirement": "required"},
        {
            "srp_id": "5",
            "name": "Member States",
            "requirement": "required",
            "value": ["DE", "FR"],
        },
        {
            "srp_id": "11",
            "name": "End of support indicator",
            "requirement": "optional",
            "value": False,
        },
        {
            "srp_id": "v26a",
            "name": "Exploited at",
            "requirement": "copied",
            "value": "2026-11-22T09:00:00Z",
        },
    ],
    "missing": ["3"],
}


def test_a_draft_round_trips_in_json():
    """A draft written by cra-clock reads back unchanged."""
    draft = ReportDraft.model_validate(DRAFT)
    assert ReportDraft.model_validate_json(draft.model_dump_json()) == draft
    assert draft.model_dump(mode="json") == DRAFT


def test_a_complete_draft_keeps_its_empty_missing_list():
    """An empty ``missing`` is how a draft says it is complete."""
    draft = ReportDraft.model_validate(DRAFT | {"missing": []})
    assert draft.model_dump(mode="json")["missing"] == []


@pytest.mark.parametrize("srp_id", ["7a", "v19", "v26a", "i31", "40"])
def test_srp_ids_follow_the_glossary(srp_id):
    """Common, vulnerability and incident IDs are all accepted."""
    ReportDraft.model_validate(DRAFT | {"missing": [srp_id]})


@pytest.mark.parametrize("srp_id", ["x1", "V19", "26b", "", "7 a"])
def test_other_srp_ids_are_errors(srp_id):
    """IDs the glossary cannot have are rejected."""
    with pytest.raises(ValidationError, match="missing"):
        ReportDraft.model_validate(DRAFT | {"missing": ["1", srp_id]})


@pytest.mark.parametrize("value", [1, {"a": "b"}, [1]])
def test_a_value_is_text_a_flag_or_a_list_of_text(value):
    """Values take the types the case file gives them, nothing else."""
    field = {"srp_id": "2", "name": "Title", "requirement": "required"}
    with pytest.raises(ValidationError, match="value"):
        ReportDraft.model_validate(
            DRAFT | {"fields": [field | {"value": value}]}
        )


def test_requirement_takes_the_four_glossary_values():
    """``mandatory`` is not one of them: the contract says ``required``."""
    field = {"srp_id": "2", "name": "Title", "requirement": "mandatory"}
    with pytest.raises(ValidationError, match="requirement"):
        ReportDraft.model_validate(DRAFT | {"fields": [field]})
