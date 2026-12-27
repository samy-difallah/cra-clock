"""Tests of the ``cra-clock`` app's global options."""

import re
from importlib.metadata import version

import pytest
import typer
from typer.testing import CliRunner

from cra_clock.cli import EXIT_USAGE, app, print_version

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


COMMANDS = [
    [],
    ["open"],
    ["record"],
    ["record", "CASE", "decision"],
    ["record", "CASE", "fix-available"],
    ["record", "CASE", "filed"],
    ["record", "CASE", "retract"],
    ["status"],
    ["draft"],
    ["validate"],
    ["csirt"],
]


@pytest.mark.parametrize("command", COMMANDS, ids=" ".join)
def test_the_help_shows_names_and_descriptions_side_by_side(command):
    """No type nor braces from Typer; no entry too long for its column."""
    result = runner.invoke(app, [*command, "--help"])
    assert result.exit_code == 0, result.output
    assert not set("<>{}") & set(result.output)
    entries = re.findall(r"^  (\S.*)$", result.output, re.MULTILINE)
    # The first one is the description of the command.
    assert len(entries) > 1
    for entry in entries[1:]:
        assert re.search(r"\S  +\S", entry), entry


def test_the_help_of_a_command_names_its_arguments():
    """The usage says what is required, the description what to give."""
    result = runner.invoke(app, ["draft", "--help"], prog_name="cra-clock")
    assert result.output == (
        "Usage: cra-clock draft [OPTIONS] CASE REPORT\n"
        "\n"
        "  Write a report draft to reports/ and show it, missing fields"
        " first.\n"
        "\n"
        "Arguments:\n"
        "  CASE    The case ID, such as 2026-0001.\n"
        "  REPORT  The report to draft: early-warning, notification or"
        " final-report.\n"
        "\n"
        "Options:\n"
        "  --format [table|json]  How to show the draft.  [default: table]\n"
        "  --help                 Show this message and exit.\n"
    )


def test_an_optional_argument_is_in_brackets():
    """``status`` works without a case."""
    result = runner.invoke(app, ["status", "--help"])
    assert "status [OPTIONS] [CASE]\n" in result.output


def test_a_usage_error_names_the_arguments_like_the_help():
    """The usage line and the ``--help`` hint show CASE, without braces."""
    result = runner.invoke(
        app, ["record", "2026-0001", "filed"], prog_name="cra-clock"
    )
    assert result.exit_code == EXIT_USAGE
    assert "Usage: cra-clock record CASE filed [OPTIONS] REPORT" in (
        result.output
    )
    assert "'cra-clock record CASE filed --help'" in result.output
    assert "Missing argument 'REPORT'" in result.output


def test_commands_are_listed_in_workflow_order():
    """``record`` comes right after ``open``, though Typer puts it last."""
    result = runner.invoke(app, ["--help"])
    listed = result.output.partition("Commands:\n")[2]
    assert re.findall(r"^  (\S+)", listed, re.MULTILINE) == [
        "open",
        "record",
        "status",
        "draft",
        "validate",
        "csirt",
    ]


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
