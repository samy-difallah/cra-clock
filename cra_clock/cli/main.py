"""The ``cra-clock`` app: global options; commands join it as they land.

Each command lives in its own module of this subpackage; this one
assembles them into the app.
"""

import sys
from importlib.metadata import version
from pathlib import Path
from typing import Annotated

import typer

from cra_clock.cli.csirt import csirt_command
from cra_clock.cli.draft import draft_command
from cra_clock.cli.open import open_command
from cra_clock.cli.options import DEFAULT_ROOT
from cra_clock.cli.record import record_app
from cra_clock.cli.status import status_command
from cra_clock.cli.validate import validate_command

DISTRIBUTION = "cra-clock"

# Plain help: since Typer 0.29, Rich help shows <bool> next to every flag.
# Click caps help at 80 columns; without the cap, lines break only where
# the terminal is too narrow.
app = typer.Typer(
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
            metavar="DIR", help="The folder holding every case folder."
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


app.command("open", help="Open a case: write its case.yaml and print its ID.")(
    open_command
)
app.add_typer(record_app, name="record")
app.command(
    "status", help="Show every deadline, its state and the case flags."
)(status_command)
app.command(
    "draft",
    help="Write a report draft to reports/ and show it, missing fields first.",
)(draft_command)
app.command(
    "validate",
    help="Check case files and timelines; print each problem found.",
)(validate_command)
app.command(
    "csirt", help="Show the coordinating CSIRT of a case or a Member State."
)(csirt_command)

# Plain help cuts a command's help with "..." to fit its line in the
# command list; given as short help, the whole text wraps instead.
for _command in [*app.registered_commands, *record_app.registered_commands]:
    _command.short_help = _command.help
record_app.info.short_help = record_app.info.help
