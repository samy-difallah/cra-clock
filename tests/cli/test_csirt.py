"""Tests of the ``csirt`` command."""

import json

import pytest
from rich.text import Text

from cra_clock.cli import EXIT_PROBLEMS, EXIT_USAGE

ESTABLISHMENT = (
    "manufacturer:\n"
    "  establishment:\n"
    "    basis: authorised_representative\n"
    "    member_state: FR\n"
)


def _plain(output):
    """Strip the terminal styles CI forces into Rich output."""
    return Text.from_ansi(output).plain


def _establish(invoke, case_id):
    """Fill in the Article 14(7) outcome of the case by hand."""
    with (invoke.root / case_id / "case.yaml").open("a") as file:
        file.write(ESTABLISHMENT)


def test_json_holds_the_sources_and_one_entry(invoke):
    """The table's format, with the requested Member State only."""
    result = invoke("csirt", "--member-state", "GR", "--format", "json")
    assert result.exit_code == 0, result.output
    document = json.loads(result.stdout)
    assert document["source_url"].startswith("https://www.enisa.europa.eu/")
    assert document["names_source_url"].startswith("https://csirtsnetwork")
    assert document["retrieved_at"] == "2026-12-18"
    (csirt,) = document["csirts"]
    assert csirt["member_state"] == "GR"
    assert csirt["websites"] == ["https://cyber.gov.gr/el-csirt/"]


def test_the_table_ends_with_the_sources(invoke):
    """The CSIRT, then where the table comes from and when."""
    result = invoke("csirt", "--member-state", "FR")
    assert result.exit_code == 0, result.output
    output = _plain(result.stdout)
    assert "CERT-FR" in output
    assert "https://www.cert.ssi.gouv.fr/contact-us/" in output
    assert "Names: https://csirtsnetwork.eu/" in output
    assert output.rstrip().endswith("Retrieved on 2026-12-18.")


def test_a_case_gives_its_member_state_and_basis(invoke, case_id):
    """The Member State recorded in manufacturer.establishment."""
    _establish(invoke, case_id)
    result = invoke("csirt", case_id)
    assert result.exit_code == 0, result.output
    output = _plain(result.stdout)
    assert f"Coordinating CSIRT of {case_id}" in output
    assert "(authorised representative)" in output
    assert "CERT-FR" in output
    as_json = invoke("csirt", case_id, "--format", "json")
    (csirt,) = json.loads(as_json.stdout)["csirts"]
    assert csirt["member_state"] == "FR"


def test_a_case_without_establishment_fails(invoke, case_id):
    """Nothing is assumed: the missing field is named on stderr."""
    result = invoke("csirt", case_id)
    assert result.exit_code == EXIT_PROBLEMS
    assert "manufacturer.establishment is not filled in" in result.stderr
    assert result.stdout == ""


def test_a_case_that_cannot_be_loaded_fails(invoke):
    """Its problems go to stderr, as for the other commands."""
    result = invoke("csirt", "2026-0009")
    assert result.exit_code == EXIT_PROBLEMS
    assert "2026-0009/case.yaml: cannot read" in result.stderr


@pytest.mark.parametrize(
    "args",
    [
        (),
        ("2026-0001", "--member-state", "FR"),
        ("--member-state", "EL"),
    ],
)
def test_usage_errors(invoke, args):
    """Exactly one of CASE and --member-state, and a known EU code."""
    result = invoke("csirt", *args)
    assert result.exit_code == EXIT_USAGE
