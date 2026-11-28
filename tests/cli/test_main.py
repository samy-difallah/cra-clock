"""Tests of the ``cra-clock`` app's global options."""

from importlib.metadata import version

import pytest
from typer.testing import CliRunner

from cra_clock.cli import app, print_version

runner = CliRunner()


@pytest.mark.parametrize("flag", ["--version", "-V"])
def test_version_prints_the_installed_version(flag):
    """``--version`` and ``-V`` print the distribution and its version."""
    result = runner.invoke(app, [flag])
    assert result.exit_code == 0
    assert result.output == f"cra-clock {version('cra-clock')}\n"


def test_print_version_does_nothing_without_the_flag(capsys):
    """Without ``--version``, the callback lets the command run."""
    print_version(False)
    assert capsys.readouterr().out == ""


def test_no_arguments_shows_the_help():
    """Without arguments, the app shows its help instead of failing."""
    result = runner.invoke(app, [])
    assert "Usage" in result.output
