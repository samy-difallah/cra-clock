"""Tests of how problems are shown."""

from pathlib import Path

import pytest

from cra_clock.case import CaseError, Problem


@pytest.mark.parametrize(
    ("problem", "text"),
    [
        (
            Problem(
                Path("cases/2026-0001/case.yaml"),
                "Field required",
                8,
                "product.version",
            ),
            "cases/2026-0001/case.yaml:8: product.version: Field required",
        ),
        (
            Problem(Path("cases/2026-0001/events.jsonl"), "cannot read"),
            "cases/2026-0001/events.jsonl: cannot read",
        ),
        (Problem(None, "too long", field="title"), "title: too long"),
    ],
)
def test_a_problem_shows_only_its_known_parts(problem, text):
    """File, line and field are left out when unknown."""
    assert str(problem) == text


def test_a_case_error_shows_one_problem_per_line():
    """The error message lists every problem it holds."""
    error = CaseError([Problem(None, "first"), Problem(None, "second")])
    assert str(error) == "first\nsecond"
