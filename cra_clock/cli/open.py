"""The ``open`` command: start a case."""

from datetime import datetime
from typing import Annotated

import typer

from cra_clock.case import CASE_FILE, CaseError, open_case
from cra_clock.cli.options import (
    TIME_EXAMPLE,
    ReportName,
    command_line,
    current_time,
    fail,
    fail_file,
    fail_root,
    in_options,
    parse_time,
    refuse_future,
    root_of,
)
from cra_clock.models import Kind


def open_command(
    ctx: typer.Context,
    kind: Annotated[
        Kind,
        typer.Option(
            # Typer 0.27 would name the option after this metavar: --KIND.
            "--kind",
            metavar="KIND",
            help="The kind of case: vulnerability (actively exploited) or"
            " incident (severe).",
        ),
    ],
    title: Annotated[
        str,
        typer.Option(
            metavar="TEXT",
            help="The name of the case, up to 255 characters; also the title"
            " of its report.",
        ),
    ],
    aware_at: Annotated[
        datetime,
        typer.Option(
            parser=parse_time,
            metavar="TIME",
            help="When you became aware, which starts the 24- and 72-hour"
            f" deadlines; with a UTC offset, such as {TIME_EXAMPLE}.",
        ),
    ],
    vulnerability: Annotated[
        list[str] | None,
        typer.Option(
            metavar="ID",
            help="A CVE or EUVD ID, such as CVE-2026-1234, for a vulnerability"
            " case; repeat the option for several.",
        ),
    ] = None,
) -> None:
    """Open a case: write its case.yaml, print its ID and what to do next.

    Args:
        ctx: The context, holding ``--root``.
        kind: What the case reports.
        title: The name of the case, SRP field 2.
        aware_at: When the manufacturer became aware.
        vulnerability: CVE and EUVD IDs.
    """
    now = current_time()
    refuse_future("--aware-at", aware_at, now)
    try:
        folder = open_case(
            root_of(ctx),
            kind,
            title,
            aware_at,
            now,
            vulnerability or (),
        )
    except CaseError as error:
        fail(in_options(error))
    except FileExistsError:
        # Only the root: a case ID already taken makes open_case try the next.
        fail_root(root_of(ctx), "is not a folder")
    except OSError as error:
        fail_file("write", error)
    case = folder.path.name
    typer.echo(case)
    # On stderr, so that a script reads the ID alone.
    draft = command_line(ctx, "draft", case, ReportName.EARLY_WARNING)
    typer.secho(
        f"Opened {case}: fill in {folder.path / CASE_FILE}, then run\n{draft}",
        dim=True,
        err=True,
    )
