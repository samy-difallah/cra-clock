"""The ``csirt`` command: the coordinating CSIRT of a case or a State."""

from typing import Annotated

import typer
from rich.table import Table
from rich.text import Text

from cra_clock.case import CASE_FILE, CaseError, Problem, load_case
from cra_clock.cli.layout import DIM, open_console, print_heading
from cra_clock.cli.options import FORMAT_METAVAR, Format, case_path, fail
from cra_clock.csirt import Csirt, CsirtTable, csirt_table, find_csirt
from cra_clock.models import Establishment

LABEL_WIDTH = 10


def csirt_command(
    ctx: typer.Context,
    case: Annotated[
        str | None,
        typer.Argument(
            metavar="CASE",
            help="The case ID, such as 2026-0001; its Member State is read"
            " from manufacturer.establishment in case.yaml.",
        ),
    ] = None,
    member_state: Annotated[
        str | None,
        typer.Option(
            metavar="CODE",
            help="The two-letter code of a Member State, to give instead of"
            " CASE; Greece is GR, not EL.",
        ),
    ] = None,
    output_format: Annotated[
        Format,
        typer.Option(
            "--format",
            metavar=FORMAT_METAVAR,
            help="How to show the CSIRT.",
        ),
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
            str(error), param_hint="'--member-state'"
        ) from error
    table = csirt_table()
    if output_format is Format.JSON:
        found = table.model_copy(update={"csirts": [csirt]})
        typer.echo(found.model_dump_json(indent=2))
        return
    _print_csirt(table, csirt, case, establishment)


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
        folder = load_case(case_path(ctx, case))
    except CaseError as error:
        fail(error)
    manufacturer = folder.case.manufacturer
    if manufacturer is None or manufacturer.establishment is None:
        msg = "manufacturer.establishment is not filled in"
        fail(
            CaseError([Problem(folder.path / CASE_FILE, msg)]),
            "give its basis and member_state (Article 14(7))",
        )
    return manufacturer.establishment


def _print_csirt(
    table: CsirtTable,
    csirt: Csirt,
    case: str | None,
    establishment: Establishment | None,
) -> None:
    """Print the CSIRT, then where the table comes from and when.

    Args:
        table: The bundled table.
        csirt: The coordinating CSIRT.
        case: The case ID, or ``None``.
        establishment: The case's Article 14(7) outcome, or ``None``.
    """
    console = open_console()
    sub = f"Member State {csirt.member_state}"
    if establishment is not None:
        basis = establishment.basis.replace("_", " ")
        sub += f" · basis: {basis} (Article 14(7))"
    name = case or csirt.member_state
    print_heading(console, name, "Coordinating CSIRT", Text(sub, style=DIM))
    # A grid, so that a long name wraps under itself.
    grid = Table.grid()
    grid.add_column(width=LABEL_WIDTH, style="bold")
    grid.add_row("CSIRT", Text(csirt.name))
    console.print(grid)
    # Soft wrap: the terminal wraps a long link, so it is copied whole.
    for index, website in enumerate(csirt.websites):
        label = "" if index else "Websites"
        line = Text.assemble(
            (label.ljust(LABEL_WIDTH), "bold"), (website, "cyan")
        )
        console.print(line, soft_wrap=True)
    sources = (
        f"Sources, retrieved {table.retrieved_at.isoformat()}:\n"
        f"  Member States and websites: {table.source_url}\n"
        f"  Names: {table.names_source_url}"
    )
    console.print(Text(sources, style=DIM), soft_wrap=True)
