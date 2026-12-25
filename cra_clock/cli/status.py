"""The ``status`` command: every deadline of one case or of all."""

from datetime import datetime
from typing import Annotated

import typer
from rich.console import Console
from rich.table import Table
from rich.text import Text

from cra_clock.case import CaseError, load_case
from cra_clock.cli.options import (
    DISCLAIMER,
    EXIT_PROBLEMS,
    AnyCase,
    Format,
    case_paths,
    current_time,
    show_time,
)
from cra_clock.clock import compute_status, status_document
from cra_clock.models import CaseStatus, State

STATE_STYLES = {
    State.OVERDUE: "bold red",
    State.DUE_SOON: "yellow",
    State.FILED_LATE: "red",
}
SECONDS_PER_MINUTE = 60
MINUTES_PER_HOUR = 60
MINUTES_PER_DAY = 24 * MINUTES_PER_HOUR


def status_command(
    ctx: typer.Context,
    case: AnyCase = None,
    output_format: Annotated[
        Format, typer.Option("--format", help="How to show the status.")
    ] = Format.TABLE,
) -> None:
    """Show every deadline, its state and the case flags.

    Args:
        ctx: The context, holding ``--root``.
        case: The case ID; every case under the root when not given.
        output_format: A table, or the status document in JSON.

    Raises:
        typer.Exit: With ``EXIT_PROBLEMS`` when a case cannot be loaded;
            the other cases are shown all the same.
    """
    now = current_time()
    statuses: list[CaseStatus] = []
    failed = False
    for path in case_paths(ctx, case):
        try:
            statuses.append(compute_status(load_case(path), now))
        except CaseError as error:
            failed = True
            for problem in error.problems:
                typer.echo(str(problem), err=True)
    document = status_document(statuses, now)
    if output_format is Format.JSON:
        typer.echo(document.model_dump_json(indent=2))
    else:
        console = Console()
        console.print(Text(f"Status at {show_time(document.generated_at)}"))
        for status in document.cases:
            console.print(_heading(status), _table(status))
        typer.echo(DISCLAIMER)
    if failed:
        raise typer.Exit(EXIT_PROBLEMS)


def _heading(status: CaseStatus) -> Text:
    """Name a case above its table, so its ID and title are never cut.

    Args:
        status: The status of the case.

    Returns:
        The case ID, its title and its flags, as plain text.
    """
    heading = f"{status.case_id}  {status.title}"
    if status.flags:
        heading += f"  [{', '.join(status.flags)}]"
    return Text(heading, style="bold")


def _table(status: CaseStatus) -> Table:
    """Lay out the deadlines of one case, in report order.

    Rule IDs never wrap, and times fold instead of losing characters:
    in a narrow terminal every value stays whole, if on several lines.

    Args:
        status: The status of the case.

    Returns:
        The table, values as plain text, never as Rich markup.
    """
    table = Table()
    table.add_column("Deadline", no_wrap=True)
    table.add_column("State")
    table.add_column("Due", overflow="fold")
    table.add_column("Remaining")
    table.add_column("Filed", overflow="fold")
    table.add_column("Missing")
    for deadline in status.deadlines:
        table.add_row(
            Text(deadline.rule_id),
            Text(
                deadline.state.replace("_", " "),
                style=STATE_STYLES.get(deadline.state, ""),
            ),
            Text(_time(deadline.due_at)),
            Text(_remaining(deadline.remaining_seconds)),
            Text(_time(deadline.filed_at)),
            Text(" ".join(deadline.missing)),
        )
    return table


def _time(value: datetime | None) -> str:
    """Show a time, or nothing when it is absent.

    Args:
        value: The time, or ``None``.

    Returns:
        UTC then local time on the next line, or an empty cell.
    """
    return "" if value is None else show_time(value, sep="\n")


def _remaining(seconds: int | None) -> str:
    """Show the time left, negative when overdue, to the minute.

    Args:
        seconds: The remaining seconds, or ``None``.

    Returns:
        Days, hours and minutes, such as ``-1d 02h 05m``.
    """
    if seconds is None:
        return ""
    sign = "-" if seconds < 0 else ""
    days, minutes = divmod(abs(seconds) // SECONDS_PER_MINUTE, MINUTES_PER_DAY)
    hours, minutes = divmod(minutes, MINUTES_PER_HOUR)
    return f"{sign}{days}d {hours:02}h {minutes:02}m"
