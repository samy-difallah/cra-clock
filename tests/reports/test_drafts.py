"""Tests of report drafts: the SRP fields of each stage and their values."""

import json

import pytest

from cra_clock.models import (
    CRA_CLOCK_VERSION,
    Report,
    ReportDraft,
    Requirement,
)
from cra_clock.reports import (
    CHOICE_FIELDS,
    SRP_FIELDS,
    build_draft,
    write_draft,
)

# The fields of each stage and kind, and those required, as §3 of the
# design states them for SRP glossary 1.8, written out rather than taken
# from the table so that a wrong row fails here.
COMMON_EW = "1 2 3 5 6 7 7a 8 9 10 11 12 13 14 15 16 17"
STAGES = [
    (
        "early_warning",
        "vulnerability",
        f"{COMMON_EW} v19 v20 v21 v22 v23 v24 v25 v26 v26a v27 40",
        "3 5 6 7",
    ),
    (
        "early_warning",
        "incident",
        f"{COMMON_EW} i31 i32 i33 i34 i35 i36 i37 i38 i39 40",
        "3 5 6 7 i31",
    ),
    (
        "notification",
        "vulnerability",
        "15 16 17 18 v21 v22 v23 v24 v25 v26a v27 40",
        "v21",
    ),
    (
        "notification",
        "incident",
        "15 16 17 18 i31 i32 i33 i34 i35 i36 i38 i39 40",
        "i32 i39",
    ),
    (
        "final_report",
        "vulnerability",
        "16 17 v22 v23 v24 v25 v27 40",
        "16 17 v22 v23 v24 v25",
    ),
    (
        "final_report",
        "incident",
        "16 17 i33 i34 i35 i36 40",
        "16 17 i33 i34 i35 i36",
    ),
]


@pytest.mark.parametrize(("report", "kind", "fields", "missing"), STAGES)
def test_each_stage_lists_its_fields_in_srp_order(
    make_folder, bare, now, report, kind, fields, missing
):
    """A bare case drafts every field of the stage; required ones miss."""
    draft = build_draft(make_folder(bare(kind)), Report(report), now)
    assert [f.srp_id for f in draft.fields] == fields.split()
    assert draft.missing == missing.split()


def test_values_come_from_the_case_in_contract_form(make_folder, bare, now):
    """Enums give their value, times RFC 3339 UTC, IDs split by scheme."""
    case = bare("vulnerability") | {
        "summary": "Unauthenticated RCE.",
        "occurred_at": "2026-11-22T10:00:00+02:00",
        "member_states": ["FR", "DE"],
        "vulnerabilities": ["euvd-2026-5", "CVE-2026-1234"],
        "product": {
            "name": "updater",
            "version": "2.1",
            "type": "important",
            "class": "II",
            "end_of_support": False,
            "components": ["libfetch"],
        },
        "details": {"measure_expected_shortly": "already_exists"},
    }
    draft = build_draft(make_folder(case), Report.EARLY_WARNING, now)
    values = {f.srp_id: f.value for f in draft.fields}
    assert draft.missing == []
    assert values == values | {
        "1": "vulnerability",
        "5": ["DE", "FR"],
        "8": "important",
        "9": "II",
        "11": False,
        "12": ["libfetch"],
        "13": "already_exists",
        "v19": ["CVE-2026-1234"],
        "v20": ["EUVD-2026-5"],
        "v26": "2026-11-23T13:05:00Z",
        "v26a": "2026-11-22T08:00:00Z",
    }
    assert values["7a"] is None


def test_the_draft_names_its_case_time_and_versions(make_folder, bare, now):
    """``generated_at`` is the ``now`` given; versions are cra-clock's."""
    draft = build_draft(
        make_folder(bare("incident")), Report.NOTIFICATION, now
    )
    assert (draft.case_id, draft.kind, draft.report) == (
        "2026-0001",
        "incident",
        "notification",
    )
    assert draft.generated_at == now
    assert draft.schema_version == "0.1.0"
    assert draft.srp_glossary_version == "1.8"
    assert draft.cra_clock_version == CRA_CLOCK_VERSION


def _fix(seq, at):
    """Return a ``fix_available`` event line."""
    return {"seq": seq, "type": "fix_available", "at": at}


def test_v22_is_the_earliest_fix_not_retracted(make_folder, bare, now):
    """A retracted fix no longer counts, nor does a later repeat."""
    events = [
        _fix(2, "2026-11-23T08:00:00Z"),
        _fix(3, "2026-11-24T08:00:00Z"),
        _fix(4, "2026-11-25T08:00:00Z"),
        {"seq": 5, "type": "retracted", "at": "2026-11-25T09:00:00Z"}
        | {"retracts": 2},
    ]
    folder = make_folder(bare("vulnerability"), *events)
    draft = build_draft(folder, Report.FINAL_REPORT, now)
    assert draft.fields[2].srp_id == "v22"
    assert draft.fields[2].value == "2026-11-24T08:00:00Z"
    assert "v22" not in draft.missing


def test_v22_is_absent_until_a_fix_is_recorded(make_folder, bare, now):
    """No ``fix_available`` event: the final report misses v22."""
    folder = make_folder(bare("vulnerability"))
    draft = build_draft(folder, Report.FINAL_REPORT, now)
    assert draft.fields[2].value is None
    assert "v22" in draft.missing


def test_text_made_of_spaces_is_still_missing(make_folder, bare, now):
    """A summary of spaces does not complete an early warning."""
    folder = make_folder(bare("incident") | {"summary": "  "})
    draft = build_draft(folder, Report.EARLY_WARNING, now)
    assert draft.fields[2].value is None
    assert "3" in draft.missing


def test_copied_and_if_available_fields_are_never_missing(
    make_folder, bare, now
):
    """Only ``required`` fields count in ``missing``."""
    incident = build_draft(
        make_folder(bare("incident")), Report.NOTIFICATION, now
    )
    copied = next(f for f in incident.fields if f.srp_id == "i31")
    assert (copied.requirement, copied.value) == (Requirement.COPIED, None)
    final = build_draft(
        make_folder(bare("vulnerability")), Report.FINAL_REPORT, now
    )
    actor = next(f for f in final.fields if f.srp_id == "v27")
    assert actor.requirement is Requirement.REQUIRED_IF_AVAILABLE
    assert "v27" not in final.missing


@pytest.mark.parametrize(
    ("answer", "report", "requirement", "missing"),
    [
        ("yes", Report.EARLY_WARNING, Requirement.REQUIRED, True),
        ("unknown", Report.EARLY_WARNING, Requirement.OPTIONAL, False),
        ("no", Report.EARLY_WARNING, None, False),
        ("yes", Report.NOTIFICATION, Requirement.COPIED, False),
        ("unknown", Report.NOTIFICATION, Requirement.COPIED, False),
        ("no", Report.NOTIFICATION, None, False),
        ("yes", Report.FINAL_REPORT, None, False),
    ],
)
def test_the_i31_description_follows_the_answer(
    make_folder, bare, now, answer, report, requirement, missing
):
    """Required for yes, optional for unknown, hidden for no."""
    details = {"suspected_malicious": answer}
    case = bare("incident") | {"details": details}
    draft = build_draft(make_folder(case), report, now)
    rows = [f for f in draft.fields if f.name.startswith("Description of")]
    assert [f.requirement for f in rows] == (
        [requirement] if requirement else []
    )
    assert ("i31" in draft.missing) is missing
    if requirement:
        details["suspected_malicious_description"] = "A ransom note."
        filled = build_draft(make_folder(case), report, now)
        assert [f.value for f in filled.fields if f.srp_id == "i31"] == [
            answer,
            "A ransom note.",
        ]
        assert "i31" not in filled.missing


def test_choice_fields_are_named_as_in_the_table():
    """A renamed field would silently lose its form labels."""
    assert {f.name for f in SRP_FIELDS} >= CHOICE_FIELDS


def test_a_later_value_stays_out_of_an_earlier_stage(make_folder, bare, now):
    """Field 18 is not part of the early warning, even when filled."""
    case = bare("vulnerability") | {"details": {"attack_vector": "network"}}
    draft = build_draft(make_folder(case), Report.EARLY_WARNING, now)
    assert "18" not in [f.srp_id for f in draft.fields]


def test_write_draft_replaces_the_file_of_its_report(make_folder, bare, now):
    """``reports/<report>.json`` reads back as the draft, rewritten."""
    folder = make_folder(bare("incident"))
    folder.path.mkdir()
    draft = build_draft(folder, Report.FINAL_REPORT, now)
    path = write_draft(folder, draft)
    assert path == folder.path / "reports" / "final-report.json"
    write_draft(folder, draft)
    assert ReportDraft.model_validate_json(path.read_text()) == draft
    assert "value" not in json.loads(path.read_text())["fields"][0]
    assert [p.name for p in path.parent.iterdir()] == ["final-report.json"]
