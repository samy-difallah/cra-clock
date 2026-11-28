"""The ``record`` commands: append one event to a case's timeline."""

from datetime import UTC, datetime
from enum import StrEnum
from typing import Annotated

import typer

from cra_clock.case import CaseError, load_case, record_event
from cra_clock.cli.options import At, By, CaseId, fail, root_of
from cra_clock.models import EVENT_ADAPTER, EventType, Report

record_app = typer.Typer(
    no_args_is_help=True,
    help="Record what happened in a case; the line is printed once written.",
)


class ReportName(StrEnum):
    """A report, as the command line names it."""

    EARLY_WARNING = "early-warning"
    NOTIFICATION = "notification"
    FINAL_REPORT = "final-report"


@record_app.callback()
def record(ctx: typer.Context, case: CaseId) -> None:
    """Pass the case folder to the record command.

    Args:
        ctx: The context; gets the case folder for the command.
        case: The case ID.
    """
    ctx.obj = root_of(ctx) / case


def _record(
    ctx: typer.Context,
    fields: dict[str, object],
    at: datetime | None,
    by: str | None,
) -> None:
    """Load the case, append the event and print its line.

    Args:
        ctx: The context, holding the case folder.
        fields: The fields of the event, without ``at`` and ``by``.
        at: When it happened; now when not given.
        by: Who records it.
    """
    now = datetime.now(UTC)
    try:
        folder = load_case(ctx.obj)
        event = record_event(folder, fields | {"at": at or now, "by": by}, now)
    except CaseError as error:
        fail(error)
    typer.echo(EVENT_ADAPTER.dump_json(event).decode())


@record_app.command(
    help="Record the decision on whether the case is reported."
)
def decision(
    ctx: typer.Context,
    reported: Annotated[
        bool,
        typer.Option(
            "--reported/--not-reported", help="Whether the case is reported."
        ),
    ],
    rationale: Annotated[str, typer.Option(help="Why.")],
    at: At = None,
    by: By = None,
) -> None:
    """Record the decision on whether the case is reported.

    Args:
        ctx: The context, holding the case folder.
        reported: Whether the case is reported.
        rationale: Why.
        at: When it was decided.
        by: Who records it.
    """
    fields = {
        "type": EventType.DECISION,
        "reported": reported,
        "rationale": rationale,
    }
    _record(ctx, fields, at, by)


@record_app.command(
    "fix-available",
    help="Record that a corrective or mitigating measure is available.",
)
def fix_available(ctx: typer.Context, at: At = None, by: By = None) -> None:
    """Record that a corrective or mitigating measure is available.

    Args:
        ctx: The context, holding the case folder.
        at: When it became available.
        by: Who records it.
    """
    _record(ctx, {"type": EventType.FIX_AVAILABLE}, at, by)


@record_app.command(help="Record that a report was filed on the SRP.")
def filed(
    ctx: typer.Context,
    report: Annotated[ReportName, typer.Argument(help="The report filed.")],
    reference: Annotated[
        str | None,
        typer.Option(metavar="ID", help="The SRP notification ID."),
    ] = None,
    at: At = None,
    by: By = None,
) -> None:
    """Record that a report was filed on the SRP.

    Args:
        ctx: The context, holding the case folder.
        report: The report filed.
        reference: The SRP notification ID.
        at: When it was filed.
        by: Who records it.
    """
    fields = {
        "type": EventType.FILED,
        "report": Report(report.replace("-", "_")),
        "reference": reference,
    }
    _record(ctx, fields, at, by)


@record_app.command(help="Cancel a wrong event; it stays in the timeline.")
def retract(
    ctx: typer.Context,
    seq: Annotated[int, typer.Argument(help="The seq of the event.")],
    at: At = None,
    by: By = None,
) -> None:
    """Cancel a wrong event; it stays in the timeline.

    Args:
        ctx: The context, holding the case folder.
        seq: The seq of the event cancelled.
        at: When it was cancelled.
        by: Who records it.
    """
    _record(ctx, {"type": EventType.RETRACTED, "retracts": seq}, at, by)
