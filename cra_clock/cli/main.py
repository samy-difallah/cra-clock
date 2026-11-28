"""The ``cra-clock`` app: global options; commands join it as they land.

Each command lives in its own module of this subpackage; this one
assembles them into the app.
"""

from importlib.metadata import version
from typing import Annotated

import typer

DISTRIBUTION = "cra-clock"

app = typer.Typer(no_args_is_help=True, add_completion=False)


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


@app.callback()
def main(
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
    """Track CRA Article 14 reporting cases: deadlines, drafts, evidence."""
