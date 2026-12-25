"""Fixtures of the example tests: a copy of the examples at a fixed now."""

import shutil
import time
from datetime import datetime
from pathlib import Path

import pytest
from typer.testing import CliRunner

from cra_clock.cli import app

EXAMPLES = Path(__file__).parents[2] / "docs" / "examples"
NOW = datetime.fromisoformat("2026-12-01T09:00:00Z")


@pytest.fixture
def paris(monkeypatch):
    """Put the machine in the zone of Paris, whatever its own is."""
    # A POSIX rule, so that no time zone database is needed.
    monkeypatch.setenv("TZ", "CET-1CEST,M3.5.0,M10.5.0/3")
    time.tzset()
    yield
    monkeypatch.undo()
    time.tzset()


@pytest.fixture
def invoke(tmp_path, monkeypatch):
    """Return a function running ``cra-clock`` on a copy of the examples.

    ``draft`` writes into the case folders, so the committed examples
    are never touched; the commands read the clock as ``NOW``.

    Returns:
        A function taking the arguments and returning the result, with
        the copied root as ``root``.
    """
    root = shutil.copytree(EXAMPLES, tmp_path / "examples")
    for command in ("status", "draft"):
        monkeypatch.setattr(
            f"cra_clock.cli.{command}.current_time", lambda: NOW
        )
    runner = CliRunner()

    def run(*args):
        """Run the app on the copied examples."""
        return runner.invoke(app, ["--root", str(root), *args])

    run.root = root
    return run
