"""The ``open`` command: start a case."""

from datetime import datetime
from typing import Annotated

import typer

from cra_clock.case import CaseError, open_case
from cra_clock.cli.options import current_time, fail, parse_time, root_of
from cra_clock.models import Kind


def open_command(
    ctx: typer.Context,
    kind: Annotated[Kind, typer.Option(help="What the case reports.")],
    title: Annotated[str, typer.Option(help="SRP field 2.")],
    aware_at: Annotated[
        datetime,
        typer.Option(
            parser=parse_time,
            metavar="TIME",
            help="When you became aware, RFC 3339 with an offset.",
        ),
    ],
    vulnerability: Annotated[
        list[str] | None,
        typer.Option(
            metavar="ID", help="A CVE or EUVD ID; repeat for several."
        ),
    ] = None,
) -> None:
    """Open a case: write its case.yaml and print its ID.

    Args:
        ctx: The context, holding ``--root``.
        kind: What the case reports.
        title: SRP field 2.
        aware_at: When the manufacturer became aware.
        vulnerability: CVE and EUVD IDs.
    """
    try:
        folder = open_case(
            root_of(ctx),
            kind,
            title,
            aware_at,
            current_time(),
            vulnerability or (),
        )
    except CaseError as error:
        fail(error)
    typer.echo(folder.path.name)
