"""The ``csirt`` command: the coordinating CSIRT of a case or a State."""

from typing import Annotated

import typer
from rich.console import Console
from rich.table import Table
from rich.text import Text

from cra_clock.case import CaseError, load_case
from cra_clock.cli.options import EXIT_PROBLEMS, Format, fail, root_of
from cra_clock.csirt import Csirt, CsirtTable, csirt_table, find_csirt
from cra_clock.models import Establishment


def csirt_command(
    ctx: typer.Context,
    case: Annotated[
        str | None,
        typer.Argument(
            metavar="CASE",
            help="The case ID, to use its manufacturer.establishment.",
        ),
    ] = None,
    member_state: Annotated[
        str | None,
        typer.Option(
            metavar="CODE",
            help="An ISO 3166-1 alpha-2 code, such as GR; instead of CASE.",
        ),
    ] = None,
    output_format: Annotated[
        Format, typer.Option("--format", help="How to show the CSIRT.")
    ] = Format.TABLE,
) -> None:
    """Show the coordinating CSIRT of a case or of a Member State.

    Args:
        ctx: The context, holding ``--root``.
        case: The case ID, whose ``manufacturer.establishment`` gives
            the Member State.
        member_state: The Member State, when no case is given.
        output_format: A table, or the table's JSON with one entry.

    Raises:
        typer.BadParameter: When both or neither of ``case`` and
            ``member_state`` are given, or the code is not found.
        typer.Exit: With ``EXIT_PROBLEMS`` when the case cannot be
            loaded or has no ``manufacturer.establishment``.
    """
    if (case is None) == (member_state is None):
        msg = "give a case ID or --member-state, exactly one of them"
        raise typer.BadParameter(msg)
    establishment = None
    if case is not None:
        establishment = _establishment(ctx, case)
        member_state = establishment.member_state
    try:
        csirt = find_csirt(str(member_state))
    except LookupError as error:
        raise typer.BadParameter(
            str(error), param_hint="--member-state"
        ) from error
    table = csirt_table()
    if output_format is Format.JSON:
        found = table.model_copy(update={"csirts": [csirt]})
        typer.echo(found.model_dump_json(indent=2))
        return
    Console().print(_table(csirt, case, establishment))
    _sources(table)


def _establishment(ctx: typer.Context, case: str) -> Establishment:
    """Read the Article 14(7) outcome recorded in a case.

    Args:
        ctx: The context, holding ``--root``.
        case: The case ID.

    Returns:
        The basis and Member State of ``manufacturer.establishment``.

    Raises:
        typer.Exit: With ``EXIT_PROBLEMS`` when the case cannot be
            loaded or does not record its establishment.
    """
    try:
        folder = load_case(root_of(ctx) / case)
    except CaseError as error:
        fail(error)
    manufacturer = folder.case.manufacturer
    if manufacturer is None or manufacturer.establishment is None:
        typer.echo(
            f"{case}/case.yaml: manufacturer.establishment is not filled"
            " in: give its basis and member_state (Article 14(7))",
            err=True,
        )
        raise typer.Exit(EXIT_PROBLEMS)
    return manufacturer.establishment


def _table(
    csirt: Csirt, case: str | None, establishment: Establishment | None
) -> Table:
    """Lay out the CSIRT, and the case basis when there is one.

    Args:
        csirt: The coordinating CSIRT.
        case: The case ID, or ``None``.
        establishment: The case's Article 14(7) outcome, or ``None``.

    Returns:
        One row, values as plain text, never as Rich markup.
    """
    title = "Coordinating CSIRT"
    if case is not None and establishment is not None:
        basis = establishment.basis.replace("_", " ")
        title = f"{title} of {case} ({basis})"
    table = Table(title=title)
    table.add_column("Member State")
    table.add_column("CSIRT")
    # Folded, never cut with an ellipsis: the links are copied from here.
    table.add_column("Websites", overflow="fold")
    table.add_row(
        Text(csirt.member_state),
        Text(csirt.name),
        Text("\n".join(csirt.websites)),
    )
    return table


def _sources(table: CsirtTable) -> None:
    """Print where the table comes from and when it was retrieved.

    Args:
        table: The bundled table.
    """
    typer.echo(f"Member States and websites: {table.source_url}")
    typer.echo(f"Names: {table.names_source_url}")
    typer.echo(f"Retrieved on {table.retrieved_at.isoformat()}.")
