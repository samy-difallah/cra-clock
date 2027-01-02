"""The ``record`` commands: append one event to a case's timeline."""

from dataclasses import replace
from datetime import datetime
from typing import Annotated, NoReturn

import typer
from rich.text import Text

from cra_clock.case import (
    CASE_FILE,
    FILING_ORDER,
    CaseError,
    CaseFolder,
    Problem,
    load_case,
    misordered_filing,
    record_event,
    repeated_fact,
)
from cra_clock.cli.layout import (
    DIM,
    REPORT_LABELS,
    TIME_FORMAT,
    open_console,
)
from cra_clock.cli.options import (
    At,
    By,
    CaseId,
    ReportName,
    case_path,
    command_line,
    current_time,
    fail,
    fail_file,
    in_options,
    refuse_future,
)
from cra_clock.models import (
    DecisionEvent,
    Event,
    EventType,
    FiledEvent,
    Report,
    RetractedEvent,
)

record_app = typer.Typer(
    no_args_is_help=True,
    help="Record what happened in a case: a decision, a fix, a filing.",
)


@record_app.callback()
def record(ctx: typer.Context, case: CaseId) -> None:
    """Pass the case ID to the record command.

    Args:
        ctx: The context; gets the case ID for the command.
        case: The case ID.
    """
    # Checked by the command: this also runs before the command's --help.
    ctx.obj = case


def _record(
    ctx: typer.Context,
    fields: dict[str, object],
    at: datetime | None,
    by: str | None,
) -> None:
    """Load the case, append the event and show it on one line.

    Args:
        ctx: The context, holding the case ID.
        fields: The fields of the event, without ``at`` and ``by``.
        at: When it happened; now when not given.
        by: Who records it.
    """
    path = case_path(ctx, ctx.obj)
    now = current_time()
    if at is not None:
        refuse_future("--at", at, now)
    try:
        folder = load_case(path)
    except CaseError as error:
        fail(error)
    seq = fields.get("retracts")
    if isinstance(seq, int) and not 1 <= seq <= len(folder.events):
        msg = f"{folder.path.name}: no event #{seq} to retract"
        fail(CaseError([Problem(None, msg)]))
    fields = fields | {"at": at or now, "by": by}
    try:
        event = record_event(folder, fields, now)
    except CaseError as error:
        _refuse(ctx, folder, fields, error)
    except OSError as error:
        fail_file("write", error)
    what = _what(event)
    if isinstance(event, RetractedEvent):
        retracted = folder.events[event.retracts - 1]
        what = f"retracts #{event.retracts} ({_what(retracted)})"
    elif isinstance(event, FiledEvent) and event.reference is not None:
        what += f" ({event.reference})"
    line = Text.assemble(
        ("✓ ", "green"),
        (f"{folder.path.name} #{event.seq}", "bold"),
        f"  {what}",
        (f"  {event.at:{TIME_FORMAT}} UTC", DIM),
    )
    # One event, one line: a long reference is never broken.
    open_console().print(line, soft_wrap=True)


def _refuse(
    ctx: typer.Context,
    folder: CaseFolder,
    fields: dict[str, object],
    error: CaseError,
) -> NoReturn:
    """Say in the terms of the command line why an event is refused.

    Args:
        ctx: The context, holding ``--root``.
        folder: The case.
        fields: The fields of the event.
        error: The problems found, in the terms of the contract.

    Raises:
        typer.Exit: Always, with ``EXIT_PROBLEMS``.
    """
    case = folder.path.name
    # A problem without a field breaks a rule of the timeline; its message
    # never holds a value given by the user.
    problems = [
        replace(p, message=f"{case}: {_as_typed(p.message)}")
        if p.field is None
        else p
        for p in in_options(error).problems
    ]
    at, report = fields["at"], fields.get("report")
    wrong = repeated_fact(folder.events, fields["type"], report)
    needed = FILING_ORDER.get(report)
    earlier = needed and repeated_fact(folder.events, EventType.FILED, needed)
    hint = None
    if wrong is None and needed and earlier is None:
        name = needed.replace("_", "-")
        hint = f"first: {command_line(ctx, 'record', case, 'filed', name)}"
    elif wrong is None and report and at < folder.case.aware_at:
        file = folder.path / CASE_FILE
        hint = f"if aware_at is wrong, correct it in {file}"
    elif wrong is None and report:
        wrong = misordered_filing(folder.events, report, at)
    if wrong is not None:
        retract = command_line(ctx, "record", case, "retract", str(wrong.seq))
        hint = f"if #{wrong.seq} is wrong, first: {retract}"
    fail(CaseError(problems), hint)


def _as_typed(message: str) -> str:
    """Name reports and events as on the command line.

    Args:
        message: A message in the terms of the contract.

    Returns:
        The message, with ``aware_at`` kept: it is a ``case.yaml`` field.
    """
    for name in (*Report, EventType.FIX_AVAILABLE):
        message = message.replace(name, name.replace("_", "-"))
    return message


def _what(event: Event) -> str:
    """Say what an event records.

    Args:
        event: The event.

    Returns:
        A few words, such as ``early warning filed``.
    """
    if isinstance(event, DecisionEvent):
        return f"decision: {'reported' if event.reported else 'not reported'}"
    if isinstance(event, FiledEvent):
        return f"{REPORT_LABELS[event.report].lower()} filed"
    return event.type.replace("_", " ")


@record_app.command(help="Record the decision to report the case or not.")
def decision(
    ctx: typer.Context,
    reported: Annotated[
        bool,
        typer.Option("--reported/--not-reported", help="What was decided."),
    ],
    rationale: Annotated[
        str,
        typer.Option(metavar="TEXT", help="The reasons for the decision."),
    ],
    at: At = None,
    by: By = None,
) -> None:
    """Record the decision to report the case or not.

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
    help="Record an available fix or mitigation; starts the final report's"
    " 14 days.",
)
def fix_available(ctx: typer.Context, at: At = None, by: By = None) -> None:
    """Record that a corrective or mitigating measure is available.

    Args:
        ctx: The context, holding the case folder.
        at: When it became available.
        by: Who records it.
    """
    _record(ctx, {"type": EventType.FIX_AVAILABLE}, at, by)


@record_app.command(
    help="Record a report you filed on ENISA's platform; cra-clock files"
    " nothing."
)
def filed(
    ctx: typer.Context,
    report: Annotated[
        ReportName,
        typer.Argument(
            metavar="REPORT",
            help="The report filed: early-warning, notification or"
            " final-report.",
        ),
    ],
    reference: Annotated[
        str | None,
        typer.Option(
            metavar="ID",
            help="The notification ID given by ENISA's reporting platform"
            " (SRP).",
        ),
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


@record_app.command(
    help="Cancel an event recorded by mistake; it stays in the timeline."
)
def retract(
    ctx: typer.Context,
    seq: Annotated[
        int,
        typer.Argument(
            metavar="SEQ",
            help="The number of the event, shown when it was recorded: 4 for"
            " #4.",
        ),
    ],
    at: At = None,
    by: By = None,
) -> None:
    """Cancel an event recorded by mistake; it stays in the timeline.

    Args:
        ctx: The context, holding the case folder.
        seq: The seq of the event cancelled.
        at: When it was cancelled.
        by: Who records it.
    """
    _record(ctx, {"type": EventType.RETRACTED, "retracts": seq}, at, by)
