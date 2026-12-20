"""Fixtures of the model tests: minimal valid inputs to start from."""

import pytest


@pytest.fixture
def case_data():
    """Return the smallest valid case file, as ``yaml.safe_load`` gives it.

    Returns:
        A dict holding only the fields ``open`` sets.
    """
    return {
        "schema_version": "0.1.0",
        "id": "2026-0001",
        "kind": "vulnerability",
        "title": "Remote code execution in the update service",
        "aware_at": "2026-11-23T14:05:00+01:00",
    }


@pytest.fixture
def event_data():
    """Return the fields every event line carries.

    Returns:
        A dict for an ``opened`` event, recorded when it happened.
    """
    return {
        "seq": 1,
        "type": "opened",
        "at": "2026-11-23T13:05:00Z",
        "recorded_at": "2026-11-23T13:05:00Z",
    }
