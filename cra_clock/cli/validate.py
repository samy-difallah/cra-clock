"""The ``validate`` command: check case folders against the contract."""

from typing import Annotated

import typer

from cra_clock.case import CaseError, load_case
from cra_clock.cli.options import EXIT_PROBLEMS, root_of


def validate_command(
    ctx: typer.Context,
    case: Annotated[
        str | None,
        typer.Argument(
            metavar="CASE", help="The case ID; every case if omitted."
        ),
    ] = None,
) -> None:
    """Check case files and timelines; print each problem found.

    Args:
        ctx: The context, holding ``--root``.
        case: The case ID; every folder under the root when not given.

    Raises:
        typer.Exit: With ``EXIT_PROBLEMS`` when a problem is found.
    """
    root = root_of(ctx)
    if case is not None:
        paths = [root / case]
    elif root.is_dir():
        # Dot folders are not cases: a root kept in git holds .git.
        paths = sorted(
            path
            for path in root.iterdir()
            if path.is_dir() and not path.name.startswith(".")
        )
    else:
        paths = []
    failed = 0
    for path in paths:
        try:
            load_case(path)
        except CaseError as error:
            failed += 1
            for problem in error.problems:
                typer.echo(str(problem))
    typer.echo(
        f"{len(paths)} case(s) checked, {failed} with problems", err=True
    )
    if failed:
        raise typer.Exit(EXIT_PROBLEMS)
