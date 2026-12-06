"""Fixtures of the draft tests: cases built in memory at a fixed time."""

from datetime import UTC, datetime

import pytest

from cra_clock.case import CaseFolder
from cra_clock.models import EVENT_ADAPTER, Case

OPENED = {
    "seq": 1,
    "type": "opened",
    "at": "2026-11-23T13:05:00Z",
    "recorded_at": "2026-11-23T13:05:00Z",
}


@pytest.fixture
def now():
    """Return the fixed time the drafts are generated at.

    Returns:
        2026-11-24 09:00 UTC.
    """
    return datetime(2026, 11, 24, 9, 0, tzinfo=UTC)


@pytest.fixture
def make_folder(tmp_path):
    """Return a function building a loaded case from its data.

    Returns:
        A function taking the case data and the events after
        ``opened``, and returning a ``CaseFolder`` in ``tmp_path``.
    """

    def make(case, *events):
        """Validate the case and its events as ``load_case`` would."""
        lines = [OPENED, *events]
        return CaseFolder(
            tmp_path / case["id"],
            Case.model_validate(case),
            [
                EVENT_ADAPTER.validate_python(
                    {"recorded_at": "2026-11-26T00:00:00Z", **line}
                )
                for line in lines
            ],
        )

    return make


@pytest.fixture
def bare():
    """Return a case file holding only what ``open`` writes.

    Returns:
        A function taking the kind and returning the case data.
    """

    def case(kind):
        """Build the bare case of that kind."""
        return {
            "schema_version": "0.1.0",
            "id": "2026-0001",
            "kind": kind,
            "title": "Remote code execution in the update service",
            "aware_at": "2026-11-23T14:05:00+01:00",
        }

    return case
