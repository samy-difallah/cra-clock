"""The ``cra-clock`` app: global options; commands join it as they land.

Each command lives in its own module of this subpackage; this one
assembles them into the app.
"""

import sys
from importlib.metadata import version
from pathlib import Path
from typing import Annotated

import typer
from typer.core import TyperArgument, TyperGroup

from cra_clock.cli.csirt import csirt_command
from cra_clock.cli.draft import draft_command
from cra_clock.cli.open import open_command
from cra_clock.cli.options import DEFAULT_ROOT
from cra_clock.cli.record import record_app
from cra_clock.cli.status import status_command
from cra_clock.cli.validate import validate_command

DISTRIBUTION = "cra-clock"

# The order in which a case goes through them; Typer lists groups last.
COMMAND_ORDER = ("open", "record", "status", "draft", "validate", "csirt")


class PlainArgument(TyperArgument):
    """An argument shown by its name alone.

    Typer adds braces, a type and ``[required]``, in ways that change
    between its versions; the usage line already says what is required.
    """

    def get_usage_pieces(self, ctx: typer.Context) -> list[str]:
        """Name the argument in the usage line and the command path.

        Args:
            ctx: The context, unused.

        Returns:
            ``CASE``, or ``[CASE]`` when it is optional.
        """
        return [self.metavar if self.required else f"[{self.metavar}]"]

    def get_help_record(self, ctx: typer.Context) -> tuple[str, str]:
        """Describe the argument in the help.

        Args:
            ctx: The context, unused.

        Returns:
            Its name and its description.
        """
        return self.metavar, self.help


class PlainGroup(TyperGroup):
    """The app's commands, in workflow order, with plain arguments."""

    def __init__(self, **settings: object) -> None:
        """Make every argument of the command tree plain.

        Args:
            settings: The settings given by Typer.
        """
        super().__init__(**settings)
        commands = [self]
        for command in commands:
            commands.extend(getattr(command, "commands", {}).values())
            for param in command.params:
                if isinstance(param, TyperArgument):
                    # Typer has no setting for the class of an argument.
                    param.__class__ = PlainArgument

    def list_commands(self, ctx: typer.Context) -> list[str]:
        """List the commands in the order of the help.

        Args:
            ctx: The context of the app.

        Returns:
            The names of the commands.
        """
        return sorted(super().list_commands(ctx), key=COMMAND_ORDER.index)


# Plain help: since Typer 0.29, Rich help shows <bool> next to every flag.
# Click caps help at 80 columns; without the cap, lines break only where
# the terminal is too narrow.
app = typer.Typer(
    cls=PlainGroup,
    no_args_is_help=True,
    add_completion=False,
    rich_markup_mode=None,
    context_settings={"max_content_width": sys.maxsize},
)


def print_version(value: bool) -> None:
    """Print ``cra-clock <version>`` and exit, when ``--version`` is given.

    Args:
        value: Whether ``--version`` was given.

    Raises:
        typer.Exit: Always when ``value`` is true, to skip the command.
    """
    if value:
        typer.echo(f"{DISTRIBUTION} {version(DISTRIBUTION)}")
        raise typer.Exit


@app.callback(
    help="Track CRA Article 14 reporting cases: deadlines, drafts, evidence."
)
def main(
    ctx: typer.Context,
    root: Annotated[
        Path,
        typer.Option(
            metavar="DIR",
            help="The folder where your cases are created and read; goes"
            " before the command.",
        ),
    ] = DEFAULT_ROOT,
    _version: Annotated[
        bool,
        typer.Option(
            "--version",
            "-V",
            callback=print_version,
            is_eager=True,
            help="Show the version and exit.",
        ),
    ] = False,
) -> None:
    """Track CRA Article 14 reporting cases: deadlines, drafts, evidence.

    Args:
        ctx: The context; gets ``--root`` for the commands.
        root: The folder holding every case folder.
    """
    ctx.obj = root


app.command(
    "open",
    help="Create a case folder with a case.yaml to fill in, and print the"
    " case ID.",
)(open_command)
app.add_typer(record_app, name="record")
app.command(
    "status",
    help="Show each case's deadlines, their states and what is still missing.",
)(status_command)
app.command(
    "draft",
    help="Write a report draft to reports/ and show it, missing fields first.",
)(draft_command)
app.command(
    "validate",
    help="Check case.yaml and events.jsonl, and show each problem found.",
)(validate_command)
app.command(
    "csirt", help="Show the coordinating CSIRT of a case or a Member State."
)(csirt_command)

# Plain help cuts a command's help with "..." to fit its line in the
# command list; given as short help, the whole text wraps instead.
for _command in [*app.registered_commands, *record_app.registered_commands]:
    _command.short_help = _command.help
record_app.info.short_help = record_app.info.help
