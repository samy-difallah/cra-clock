"""Tests of the CSIRT lookup and its bundled table."""

import pytest

from cra_clock.csirt import csirt_table, find_csirt
from cra_clock.models import EU_MEMBER_STATES


def test_the_table_has_one_coordinator_per_member_state_in_order():
    """Every EU Member State once, sorted by its ISO code."""
    states = [csirt.member_state for csirt in csirt_table().csirts]
    assert states == sorted(EU_MEMBER_STATES)


def test_every_entry_has_a_name_and_secure_links():
    """No empty name, at least one link, every link over HTTPS."""
    for csirt in csirt_table().csirts:
        assert csirt.name
        assert csirt.websites
        assert all(url.startswith("https://") for url in csirt.websites)


def test_the_table_names_its_sources():
    """ENISA's list for the links, the CSIRTs Network for the names."""
    table = csirt_table()
    assert table.source_url.startswith("https://www.enisa.europa.eu/")
    assert table.names_source_url.startswith("https://csirtsnetwork.eu/")


def test_find_csirt_returns_the_entry_of_the_member_state():
    """Greece is GR; its links keep the order of ENISA's list."""
    csirt = find_csirt("GR")
    assert csirt.member_state == "GR"
    assert csirt.name == "National Cyber Security Authority (GR) CSIRT"
    assert find_csirt("DE").websites == [
        "https://www.bsi.bund.de/CERT-Bund/",
        "https://www.bsi.bund.de/EN/CERT-Bund/",
    ]


@pytest.mark.parametrize("code", ["EL", "gr", "NO", ""])
def test_find_csirt_rejects_what_is_not_an_eu_iso_code(code):
    """The EU's own EL, lowercase codes and EEA States are not found."""
    with pytest.raises(LookupError, match="not the ISO code"):
        find_csirt(code)
