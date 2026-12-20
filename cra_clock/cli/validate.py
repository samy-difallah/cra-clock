"""The ``validate`` command: check case folders against the contract."""

import typer

from cra_clock.case import CaseError, load_case
from cra_clock.cli.options import EXIT_PROBLEMS, AnyCase, case_paths


def validate_command(ctx: typer.Context, case: AnyCase = None) -> None:
    """Check case files and timelines; print each problem found.

    Args:
        ctx: The context, holding ``--root``.
        case: The case ID; every folder under the root when not given.

    Raises:
        typer.Exit: With ``EXIT_PROBLEMS`` when a problem is found.
    """
    paths = case_paths(ctx, case)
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
