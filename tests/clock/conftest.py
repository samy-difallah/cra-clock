"""Fixtures of the clock tests: cases built in memory at fixed times."""

import pytest

from cra_clock.case import CaseFolder
from cra_clock.models import EVENT_ADAPTER, Case

AWARE_AT = "2026-11-23T13:05:00Z"


@pytest.fixture
def make_folder(tmp_path):
    """Return a function building a loaded case from its kind and events.

    Returns:
        A function taking the kind, the events after ``opened`` (each
        without ``seq``, numbered in order) and case fields to add, and
        returning a ``CaseFolder`` in ``tmp_path``.
    """

    def make(kind, *events, **fields):
        """Validate the case and its events as ``load_case`` would."""
        case = {
            "schema_version": "0.1.0",
            "id": "2026-0001",
            "kind": kind,
            "title": "Remote code execution in the update service",
            "aware_at": AWARE_AT,
            **fields,
        }
        lines = [{"type": "opened", "at": AWARE_AT}, *events]
        return CaseFolder(
            tmp_path / case["id"],
            Case.model_validate(case),
            [
                EVENT_ADAPTER.validate_python(
                    {"seq": seq, "recorded_at": "2027-12-31T00:00:00Z", **e}
                )
                for seq, e in enumerate(lines, start=1)
            ],
        )

    return make
