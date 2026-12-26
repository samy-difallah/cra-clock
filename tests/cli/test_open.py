"""Tests of the ``open`` command."""

import pytest
from rich.text import Text

from cra_clock.case import CASE_FILE, load_case
from cra_clock.cli import EXIT_PROBLEMS, EXIT_USAGE


def test_open_prints_the_case_id_and_creates_the_case(invoke, case_id):
    """The ID is alone on stdout; the case loads with its values."""
    assert case_id == "2026-0001"
    case = load_case(invoke.root / case_id).case
    assert case.title == "Remote code execution"
    assert case.aware_at.isoformat() == "2026-11-23T13:05:00+00:00"


def test_open_says_what_to_do_next_on_stderr(invoke):
    """The hint names the file to fill in, stdout keeps the ID alone."""
    result = invoke(
        "open",
        "--kind",
        "incident",
        "--title",
        "Ransomware",
        "--aware-at",
        "2026-12-01T08:00:00+01:00",
    )
    assert result.stdout == "2026-0001\n"
    file = invoke.root / "2026-0001" / CASE_FILE
    assert Text.from_ansi(result.stderr).plain == (
        f"Opened 2026-0001: fill in {file}, then run\n"
        "cra-clock draft 2026-0001 early-warning\n"
    )


def test_open_takes_vulnerabilities(invoke, case_id):
    """``--vulnerability`` repeats; IDs are uppercased and sorted."""
    result = invoke(
        "open",
        "--kind",
        "vulnerability",
        "--title",
        "Two CVEs",
        "--aware-at",
        "2026-11-24T00:00:00Z",
        "--vulnerability",
        "cve-2026-2",
        "--vulnerability",
        "CVE-2026-1",
    )
    assert result.stdout == "2026-0002\n"
    case = load_case(invoke.root / "2026-0002").case
    assert case.vulnerabilities == ["CVE-2026-1", "CVE-2026-2"]


@pytest.mark.parametrize(
    "aware_at", ["2026-11-23T14:05:00", "2026-11-23", "yesterday"]
)
def test_a_time_without_offset_is_a_usage_error(invoke, aware_at):
    """Times need an offset; nothing is assumed, nothing is written."""
    result = invoke(
        "open", "--kind", "incident", "--title", "T", "--aware-at", aware_at
    )
    assert result.exit_code == EXIT_USAGE
    # Typer forces colours when GITHUB_ACTIONS is set, as in CI.
    stderr = Text.from_ansi(result.stderr).plain
    assert "Invalid value for '--aware-at'" in stderr
    assert not invoke.root.exists()


def test_values_over_the_srp_limits_are_rejected(invoke):
    """A title over 255 characters fails with its field, exit code 1."""
    result = invoke(
        "open",
        "--kind",
        "incident",
        "--title",
        "x" * 256,
        "--aware-at",
        "2026-11-23T13:05:00Z",
    )
    assert result.exit_code == EXIT_PROBLEMS
    assert result.stdout == ""
    assert result.stderr.startswith("title: String should have at most 255")
