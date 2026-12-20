"""Tests of the ``cra-clock`` app's global options."""

from importlib.metadata import version

import pytest
import typer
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


@pytest.mark.parametrize(
    "command",
    [[], ["open"], ["record", "2026-0001", "decision"], ["status"]],
)
def test_the_help_shows_no_type_next_to_flags(command):
    """Plain help: Typer 0.29's Rich help adds ``<bool>`` to flags."""
    result = runner.invoke(app, [*command, "--help"])
    assert result.exit_code == 0, result.output
    assert "--help" in result.output
    assert "<bool>" not in result.output


def test_every_command_is_listed_with_its_whole_help():
    """Short help is the whole help, so plain help never cuts it."""
    groups = [typer.main.get_command(app)]
    seen = set()
    while groups:
        group = groups.pop()
        for command in group.commands.values():
            assert command.short_help == command.help, command.name
            seen.add(command.name)
            if hasattr(command, "commands"):
                groups.append(command)
    assert seen == {
        "open",
        "record",
        "decision",
        "fix-available",
        "filed",
        "retract",
        "status",
        "draft",
        "validate",
        "csirt",
    }


def test_the_help_breaks_lines_only_at_the_terminal_width(monkeypatch, capsys):
    """A wide terminal shows each command on one line, past 80 columns."""
    monkeypatch.setenv("COLUMNS", "200")
    with pytest.raises(SystemExit):
        app(["--help"])
    lines = capsys.readouterr().out.splitlines()
    assert any(
        line.startswith("  draft") and line.endswith("missing fields first.")
        for line in lines
    )
