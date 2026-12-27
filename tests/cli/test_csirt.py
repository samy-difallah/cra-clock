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
SOURCES = """\
Sources, retrieved 2026-12-18:
  Member States and websites: https://www.enisa.europa.eu/topics/\
product-security/vulnerability-services/\
eu-incident-response-and-cyber-crisis-management/\
single-reporting-platform-srp/list-of-csirts-designated-as-coordinators
  Names: https://csirtsnetwork.eu/csirt-minisite/@teams
"""
FRANCE = f"""\
FR  Coordinating CSIRT
Member State FR
CSIRT     CERT-FR
Websites  https://www.cert.ssi.gouv.fr/contact-us/
{SOURCES}"""
SPAIN = f"""\
ES  Coordinating CSIRT
Member State ES
CSIRT     INCIBE-CERT
Websites  https://www.incibe.es/incibe-cert/sobre-incibe-cert/\
notificaciones-vulnerabilidades-incidentes-CRA
          https://www.incibe.es/en/incibe-cert/about-us/\
reporting-vulnerabilities-incidents-CRA
{SOURCES}"""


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


@pytest.mark.parametrize("columns", ["80", "120", None])
@pytest.mark.parametrize(("code", "expected"), [("FR", FRANCE), ("ES", SPAIN)])
def test_the_layout_keeps_links_whole_at_every_width(
    invoke, monkeypatch, columns, code, expected
):
    """At 80 columns, at 120 and piped, no line break inside a link."""
    if columns is None:
        monkeypatch.delenv("COLUMNS", raising=False)
    else:
        monkeypatch.setenv("COLUMNS", columns)
    result = invoke("csirt", "--member-state", code)
    assert result.exit_code == 0, result.output
    assert _plain(result.stdout) == expected


def test_a_long_name_wraps_under_itself(invoke, monkeypatch):
    """The longest name of the table does not fit in 80 columns."""
    monkeypatch.setenv("COLUMNS", "80")
    result = invoke("csirt", "--member-state", "LV")
    lines = [line.rstrip() for line in _plain(result.stdout).splitlines()]
    assert lines[2].startswith("CSIRT     Information Technologies")
    assert lines[3] == "          (CERT.LV)"


def test_a_case_gives_its_member_state_and_basis(invoke, case_id):
    """The Member State recorded in manufacturer.establishment."""
    _establish(invoke, case_id)
    result = invoke("csirt", case_id)
    assert result.exit_code == 0, result.output
    output = _plain(result.stdout)
    assert output.startswith(
        f"{case_id}  Coordinating CSIRT\n"
        "Member State FR · basis: authorised representative (Article 14(7))\n"
        "CSIRT     CERT-FR\n"
    )
    as_json = invoke("csirt", case_id, "--format", "json")
    (csirt,) = json.loads(as_json.stdout)["csirts"]
    assert csirt["member_state"] == "FR"


def test_a_case_without_establishment_fails(invoke, case_id):
    """Nothing is assumed: the missing field is named on stderr."""
    result = invoke("csirt", case_id)
    assert result.exit_code == EXIT_PROBLEMS
    assert result.stderr == (
        f"Error: {invoke.root / case_id / 'case.yaml'}:"
        " manufacturer.establishment is not filled in\n"
        "       give its basis and member_state (Article 14(7))\n"
    )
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
