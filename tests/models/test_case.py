"""Tests of the case file model: required fields, limits and case rules."""

from datetime import UTC, datetime

import pytest
from pydantic import ValidationError

from cra_clock.models import Case, Kind, ProductClass

# Limits as SRP glossary 1.8 states them, written out rather than taken
# from the constants so that a wrong constant fails here.
DETAIL_LIMITS = [
    ("vulnerability", "user_action", 4000),
    ("vulnerability", "sensitivity", 255),
    ("vulnerability", "measures_taken", 2000),
    ("vulnerability", "user_measures", 4000),
    ("vulnerability", "attack_vector", 255),
    ("vulnerability", "general_information", 4000),
    ("vulnerability", "update_details", 2000),
    ("vulnerability", "severity", 4000),
    ("vulnerability", "impact", 4000),
    ("vulnerability", "malicious_actor", 100),
    ("incident", "general_information", 4000),
    ("incident", "mitigation_measures", 4000),
    ("incident", "severity", 4000),
    ("incident", "impact", 4000),
    ("incident", "root_cause", 255),
    ("incident", "initial_assessment", 4000),
]
PRODUCT_LIMITS = [
    ("name", 255),
    ("version", 255),
    ("additional_information", 255),
    ("category", 255),
]


def test_the_fields_set_by_open_are_enough(case_data):
    """A case holding only what ``open`` writes is valid."""
    case = Case.model_validate(case_data)
    assert case.kind is Kind.VULNERABILITY
    assert case.aware_at == datetime(2026, 11, 23, 13, 5, tzinfo=UTC)
    assert case.member_states == []
    assert case.details.severity is None


@pytest.mark.parametrize(
    "field", ["schema_version", "id", "kind", "title", "aware_at"]
)
@pytest.mark.parametrize("empty", [None, "", "  "])
def test_the_fields_set_by_open_are_required(case_data, field, empty):
    """Absent or empty, a field ``open`` sets is an error."""
    case_data[field] = empty
    with pytest.raises(ValidationError, match=field):
        Case.model_validate(case_data)
    del case_data[field]
    with pytest.raises(ValidationError, match=field):
        Case.model_validate(case_data)


@pytest.mark.parametrize(
    "occurred_at", ["2026-11-23T13:04:59Z", "2026-11-23T14:05:00+01:00"]
)
def test_the_facts_may_occur_up_to_aware_at(case_data, occurred_at):
    """One second before ``aware_at``, or at the same instant."""
    Case.model_validate(case_data | {"occurred_at": occurred_at})


@pytest.mark.parametrize("kind", ["vulnerability", "incident"])
def test_the_facts_never_occur_after_aware_at(case_data, kind):
    """One second after is an error, whatever the order of the fields."""
    late = {"kind": kind, "occurred_at": "2026-11-23T13:05:01Z"}
    for data in (case_data | late, late | case_data | {"kind": kind}):
        with pytest.raises(ValidationError, match="not be after aware_at"):
            Case.model_validate(data)


@pytest.mark.parametrize("version", ["0.1.0", "0.2.0", "0.1.7"])
def test_schema_version_accepts_the_same_major(case_data, version):
    """Any version with cra-clock's major version is accepted."""
    case_data["schema_version"] = version
    assert Case.model_validate(case_data).schema_version == version


@pytest.mark.parametrize("version", ["1.0.0", "0.1", "v0.1.0", "10.1.0"])
def test_schema_version_rejects_another_major(case_data, version):
    """Another major version, or not semver, is an error."""
    case_data["schema_version"] = version
    with pytest.raises(ValidationError, match="schema_version"):
        Case.model_validate(case_data)


@pytest.mark.parametrize("case_id", ["2026-1", "2026-00001", "26-0001", "x"])
def test_case_id_is_year_and_four_digits(case_data, case_id):
    """The ID has the ``<year>-<seq>`` form ``open`` gives it."""
    case_data["id"] = case_id
    with pytest.raises(ValidationError, match="id"):
        Case.model_validate(case_data)


def test_a_wrong_type_is_an_error_not_a_conversion(case_data):
    """``"yes"`` is not a bool and ``1`` is not a title."""
    case_data["product"] = {"name": "p", "version": "1"}
    case_data["product"]["end_of_support"] = "yes"
    with pytest.raises(ValidationError, match="end_of_support"):
        Case.model_validate(case_data)
    case_data["product"]["end_of_support"] = True
    case_data["title"] = 1
    with pytest.raises(ValidationError, match="title"):
        Case.model_validate(case_data)


@pytest.mark.parametrize(
    ("field", "limit"), [("title", 255), ("summary", 4000)]
)
def test_case_text_limits(case_data, field, limit):
    """Title and summary hold up to their SRP limit, not one more."""
    case_data[field] = "x" * limit
    Case.model_validate(case_data)
    case_data[field] = "x" * (limit + 1)
    with pytest.raises(ValidationError, match=field):
        Case.model_validate(case_data)


@pytest.mark.parametrize(("kind", "field", "limit"), DETAIL_LIMITS)
def test_detail_limits(case_data, kind, field, limit):
    """Each narrative field holds up to its SRP limit, not one more."""
    case_data["kind"] = kind
    case_data["details"] = {field: "x" * limit}
    Case.model_validate(case_data)
    case_data["details"] = {field: "x" * (limit + 1)}
    with pytest.raises(ValidationError, match=field):
        Case.model_validate(case_data)


@pytest.mark.parametrize(("field", "limit"), PRODUCT_LIMITS)
def test_product_limits(case_data, field, limit):
    """Each product field holds up to its limit, not one more."""
    product = {"name": "p", "version": "1"}
    case_data["product"] = product | {field: "x" * limit}
    Case.model_validate(case_data)
    case_data["product"] = product | {field: "x" * (limit + 1)}
    with pytest.raises(ValidationError, match=field):
        Case.model_validate(case_data)


def test_component_names_are_limited_one_by_one(case_data):
    """Each component name holds up to 255 characters."""
    product = {"name": "p", "version": "1"}
    case_data["product"] = product | {"components": ["x" * 255, "y"]}
    Case.model_validate(case_data)
    case_data["product"] = product | {"components": ["y", "x" * 256]}
    with pytest.raises(ValidationError, match="components"):
        Case.model_validate(case_data)


@pytest.mark.parametrize("field", ["name", "version"])
def test_a_given_product_needs_name_and_version(case_data, field):
    """A product block without its name or version is an error."""
    case_data["product"] = {"name": "p", "version": "1"}
    del case_data["product"][field]
    with pytest.raises(ValidationError, match=field):
        Case.model_validate(case_data)


def test_product_class_goes_with_important_products(case_data):
    """``class`` is read from YAML and allowed only on important ones."""
    product = {"name": "p", "version": "1", "class": "II"}
    case_data["product"] = product | {"type": "important"}
    case = Case.model_validate(case_data)
    assert case.product.product_class is ProductClass.CLASS_II
    for product_type in ("default", "critical", None):
        case_data["product"] = product | {"type": product_type}
        with pytest.raises(ValidationError, match="class"):
            Case.model_validate(case_data)


def test_member_states_are_sorted_and_deduplicated(case_data):
    """The list is normalized so that output is stable."""
    case_data["member_states"] = ["FR", "GR", "DE", "FR"]
    assert Case.model_validate(case_data).member_states == ["DE", "FR", "GR"]


@pytest.mark.parametrize("code", ["EL", "UK", "NO", "fr", "FRA"])
def test_member_states_are_eu_iso_codes(case_data, code):
    """Greece is GR; non-EU and malformed codes are errors."""
    case_data["member_states"] = [code]
    with pytest.raises(ValidationError, match="member_states"):
        Case.model_validate(case_data)


def test_establishment_needs_basis_and_member_state(case_data):
    """The Article 14(7) outcome is the pair of a basis and a state."""
    establishment = {"basis": "importer", "member_state": "GR"}
    case_data["manufacturer"] = {"establishment": establishment}
    Case.model_validate(case_data)
    case_data["manufacturer"] = {"establishment": {"basis": "importer"}}
    with pytest.raises(ValidationError, match="member_state"):
        Case.model_validate(case_data)


def test_vulnerabilities_are_uppercased_sorted_and_deduplicated(case_data):
    """IDs are normalized so that output is stable."""
    case_data["vulnerabilities"] = [
        "EUVD-2026-12345",
        "cve-2026-0042",
        "CVE-2026-0042",
    ]
    assert Case.model_validate(case_data).vulnerabilities == [
        "CVE-2026-0042",
        "EUVD-2026-12345",
    ]


@pytest.mark.parametrize("vulnerability", ["GHSA-xxxx", "CVE-26-1", "CVE"])
def test_vulnerabilities_are_cve_or_euvd_ids(case_data, vulnerability):
    """Other identifiers are errors."""
    case_data["vulnerabilities"] = [vulnerability]
    with pytest.raises(ValidationError, match="vulnerabilities"):
        Case.model_validate(case_data)


@pytest.mark.parametrize(
    ("field", "value"),
    [("update_details", "x"), ("malicious_actor", "x")],
)
def test_vulnerability_details_are_rejected_on_incidents(
    case_data, field, value
):
    """A vulnerability-only field on an incident case is an error."""
    case_data["kind"] = "incident"
    case_data["details"] = {field: value}
    with pytest.raises(ValidationError, match=f"details.{field}"):
        Case.model_validate(case_data)


def test_vulnerabilities_are_rejected_on_incidents(case_data):
    """An incident case lists no vulnerability IDs."""
    case_data["kind"] = "incident"
    case_data["vulnerabilities"] = ["CVE-2026-0042"]
    with pytest.raises(ValidationError, match="vulnerabilities"):
        Case.model_validate(case_data)


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("suspected_malicious", "unknown"),
        ("suspected_malicious_description", "x"),
        ("mitigation_measures", "x"),
        ("root_cause", "x"),
        ("initial_assessment", "x"),
    ],
)
def test_incident_details_are_rejected_on_vulnerabilities(
    case_data, field, value
):
    """An incident-only field on a vulnerability case is an error."""
    case_data["details"] = {field: value}
    with pytest.raises(ValidationError, match=f"details.{field}"):
        Case.model_validate(case_data)


@pytest.mark.parametrize("answer", ["yes", "no", "already_exists"])
def test_measure_expected_shortly_answers(case_data, answer):
    """Field 13 takes yes, no or already_exists, and nothing else."""
    case_data["details"] = {"measure_expected_shortly": answer}
    Case.model_validate(case_data)
    case_data["details"] = {"measure_expected_shortly": True}
    with pytest.raises(ValidationError, match="measure_expected_shortly"):
        Case.model_validate(case_data)


@pytest.mark.parametrize("answer", ["yes", "no", "unknown"])
def test_suspected_malicious_answers(case_data, answer):
    """Field i31 takes yes, no or unknown, and nothing else."""
    case_data["kind"] = "incident"
    case_data["details"] = {"suspected_malicious": answer}
    Case.model_validate(case_data)
    case_data["details"] = {"suspected_malicious": "maybe"}
    with pytest.raises(ValidationError, match="suspected_malicious"):
        Case.model_validate(case_data)


@pytest.mark.parametrize("answer", ["yes", "unknown"])
def test_the_i31_description_has_no_limit(case_data, answer):
    """Glossary 1.8 states no limit for it, so none is enforced."""
    case_data["kind"] = "incident"
    text = "x" * 4001
    details = {
        "suspected_malicious": answer,
        "suspected_malicious_description": text,
    }
    case = Case.model_validate(case_data | {"details": details})
    assert case.details.suspected_malicious_description == text


def test_the_i31_description_is_rejected_when_the_answer_is_no(case_data):
    """The form hides it for ``no``; an empty one is only absent."""
    case_data["kind"] = "incident"
    details = {"suspected_malicious": "no"}
    case_data["details"] = details | {"suspected_malicious_description": ""}
    Case.model_validate(case_data)
    case_data["details"] = details | {"suspected_malicious_description": "x"}
    with pytest.raises(ValidationError, match="not allowed when"):
        Case.model_validate(case_data)
