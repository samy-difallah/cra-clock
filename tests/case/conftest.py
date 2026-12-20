"""Fixtures of the case folder tests: a fixed time and opened cases."""

from datetime import UTC, datetime

import pytest

from cra_clock.case import open_case
from cra_clock.models import Kind


@pytest.fixture
def now():
    """Return the fixed time the tests open and record at.

    Returns:
        2026-11-23 14:00 UTC.
    """
    return datetime(2026, 11, 23, 14, 0, tzinfo=UTC)


@pytest.fixture
def root(tmp_path):
    """Return a root for cases that does not exist yet.

    Returns:
        ``<tmp_path>/cases``.
    """
    return tmp_path / "cases"


@pytest.fixture
def vulnerability(root, now):
    """Open a vulnerability case.

    Returns:
        The opened case folder.
    """
    return open_case(
        root,
        Kind.VULNERABILITY,
        "Remote code execution in the update service",
        datetime.fromisoformat("2026-11-23T14:05:00+01:00"),
        now,
        ["cve-2026-1234"],
    )


@pytest.fixture
def incident(root, now):
    """Open an incident case.

    Returns:
        The opened case folder.
    """
    return open_case(
        root,
        Kind.INCIDENT,
        "Intrusion in the build system",
        datetime.fromisoformat("2026-11-23T10:00:00Z"),
        now,
    )
