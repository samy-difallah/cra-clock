"""Fixtures of the command tests: a case root and an opened case."""

import pytest
from typer.testing import CliRunner

from cra_clock.cli import app

AWARE_AT = "2026-11-23T14:05:00+01:00"


@pytest.fixture
def invoke(tmp_path):
    """Return a function running ``cra-clock --root <tmp>/cases ...``.

    Returns:
        A function taking the arguments and returning the result.
    """
    runner = CliRunner()
    root = tmp_path / "cases"

    def run(*args):
        """Run the app with the test root."""
        return runner.invoke(app, ["--root", str(root), *args])

    run.root = root
    return run


@pytest.fixture
def case_id(invoke):
    """Open a vulnerability case through the command line.

    Returns:
        The case ID printed by ``open``.
    """
    result = invoke(
        "open",
        "--kind",
        "vulnerability",
        "--title",
        "Remote code execution",
        "--aware-at",
        AWARE_AT,
    )
    assert result.exit_code == 0, result.output
    return result.stdout.strip()
