"""The ``status`` command: every deadline of one case or of all."""

from datetime import datetime
from typing import Annotated

import typer
from rich import box
from rich.console import Console
from rich.table import Table
from rich.text import Text

from cra_clock.case import CaseError, load_case
from cra_clock.cli.layout import (
    DIM,
    REPORT_LABELS,
    TIME_FORMAT,
    local_offset,
    open_console,
    print_disclaimer,
    print_heading,
)
from cra_clock.cli.options import (
    EXIT_PROBLEMS,
    FORMAT_METAVAR,
    AnyCase,
    Format,
    case_paths,
    command_line,
    current_time,
    print_problems,
)
from cra_clock.clock import compute_status, status_document
from cra_clock.models import CaseStatus, Flag, RuleId, State, StatusDocument

STATE_STYLES = {
    State.WAITING: DIM,
    State.OPEN: "cyan",
    State.DUE_SOON: "bold yellow",
    State.OVERDUE: "bold red",
    State.FILED_ON_TIME: "green",
    State.FILED_LATE: "red",
    State.NOT_REQUIRED: DIM,
}
FLAG_STYLES = {
    Flag.DECISION_MISSING: "yellow",
    Flag.FIX_NOT_RECORDED: "yellow",
    Flag.FIELDS_MISSING: "yellow",
    Flag.FILED_LATE: "red",
}
PERIOD_LABELS = {
    RuleId.EARLY_WARNING_24H: "24 h",
    RuleId.NOTIFICATION_72H: "72 h",
    RuleId.FINAL_REPORT_VULNERABILITY_14D: "14 d",
    RuleId.FINAL_REPORT_INCIDENT_1M: "1 month",
}
# Fixed, so that the tables of every case line up; 79 columns in all.
REPORT_WIDTH = 24
STATE_WIDTH = 13
DUE_WIDTH = 16
REMAINING_WIDTH = 17
SECONDS_PER_MINUTE = 60
MINUTES_PER_HOUR = 60
MINUTES_PER_DAY = 24 * MINUTES_PER_HOUR


def status_command(
    ctx: typer.Context,
    case: AnyCase = None,
    output_format: Annotated[
        Format,
        typer.Option(
            "--format",
            metavar=FORMAT_METAVAR,
            help="How to show the status.",
        ),
    ] = Format.TABLE,
) -> None:
    """Show each case's deadlines, their states and what is still missing.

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
            print_problems(error)
    document = status_document(statuses, now)
    if output_format is Format.JSON:
        typer.echo(document.model_dump_json(indent=2))
    else:
        console = open_console()
        console.print(_summary(document))
        for status in document.cases:
            console.print()
            _print_case(ctx, console, status)
        print_disclaimer(console)
    if failed:
        raise typer.Exit(EXIT_PROBLEMS)


def _summary(document: StatusDocument) -> Text:
    """Sum up every case in the first line.

    Args:
        document: The status document.

    Returns:
        The time of the status, the number of cases, and how many have
        an overdue deadline or one due soon.
    """
    now = document.generated_at
    local = now.astimezone()
    same_day = local.date() == now.date()
    count = len(document.cases)
    summary = Text.assemble(
        ("Status", "bold"),
        f" at {now:{TIME_FORMAT}} UTC ",
        (f"({local:{'%H:%M' if same_day else TIME_FORMAT}} local)", DIM),
        f"  ·  {count} case{'' if count == 1 else 's'}",
    )
    for state in (State.OVERDUE, State.DUE_SOON):
        cases = sum(
            any(d.state is state for d in status.deadlines)
            for status in document.cases
        )
        if cases:
            summary.append("  ·  ")
            summary.append(
                f"{cases} {_words(state)}", style=STATE_STYLES[state]
            )
    return summary


def _print_case(
    ctx: typer.Context, console: Console, status: CaseStatus
) -> None:
    """Print one case: heading, deadlines, then what to fill in next.

    Args:
        ctx: The context, holding ``--root``.
        console: Where to print.
        status: The status of the case.
    """
    decision = "none" if status.decision is None else _words(status.decision)
    sub = Text.assemble((f"{status.kind} · decision: {decision}", DIM))
    for flag in status.flags:
        sub.append("  ")
        sub.append(f" {_words(flag)} ", style=f"reverse {FLAG_STYLES[flag]}")
    print_heading(console, status.case_id, status.title, sub)
    console.print(_table(status))
    if Flag.FIELDS_MISSING in status.flags:
        # The flag is about the first report still to file.
        deadline = next(
            d
            for d in status.deadlines
            if d.filed_at is None and d.state is not State.NOT_REQUIRED
        )
        label = REPORT_LABELS[deadline.report].lower()
        missing = " ".join(deadline.missing)
        report = deadline.report.replace("_", "-")
        console.print(
            Text(f"  Missing for the {label}: {missing}", style="yellow")
        )
        draft = command_line(ctx, "draft", status.case_id, report)
        # Soft wrap: a command is copied whole.
        console.print(Text(f"  → {draft}", style=DIM), soft_wrap=True)


def _table(status: CaseStatus) -> Table:
    """Lay out the deadlines of one case, in report order.

    Args:
        status: The status of the case.

    Returns:
        The table, the next deadline marked. Local times share the
        offset of the header, unless daylight saving time changes it
        between them: each then shows its own.
    """
    offsets = {
        local_offset(time)
        for deadline in status.deadlines
        for time in (deadline.due_at, deadline.filed_at)
        if time is not None
    }
    one_offset = len(offsets) == 1
    local = f"local {offsets.pop()}" if one_offset else "local"
    table = Table(box=box.SIMPLE_HEAD, pad_edge=False, show_edge=False)
    table.add_column("Report", width=REPORT_WIDTH)
    table.add_column("State", width=STATE_WIDTH)
    table.add_column(Text.assemble("Due UTC\n", (local, DIM)), width=DUE_WIDTH)
    table.add_column(
        Text.assemble("Remaining\n", ("or filed", DIM)), width=REMAINING_WIDTH
    )
    for deadline in status.deadlines:
        style = STATE_STYLES[deadline.state]
        mark = "▶" if deadline.rule_id == status.next else " "
        label = REPORT_LABELS[deadline.report]
        table.add_row(
            Text.assemble(
                (mark, "bold"),
                f" {label} · {PERIOD_LABELS[deadline.rule_id]}",
            ),
            Text(_words(deadline.state), style=style),
            _time(deadline.due_at, "", not one_offset),
            Text(_remaining(deadline.remaining_seconds), style=style)
            if deadline.filed_at is None
            else _time(deadline.filed_at, style, not one_offset),
        )
    return table


def _words(name: str) -> str:
    """Show a state, a flag or a decision as words.

    Args:
        name: Its name in the contract, in snake case.

    Returns:
        The name with spaces.
    """
    return name.replace("_", " ")


def _time(value: datetime | None, style: str, with_offset: bool) -> Text:
    """Show a time to the minute, or nothing when it is absent.

    Args:
        value: The time, or ``None``.
        style: The style of the UTC time.
        with_offset: Whether to add its offset to the local time.

    Returns:
        UTC, then local time on the next line, or an empty cell.
    """
    if value is None:
        return Text("")
    local = f"{value.astimezone():{TIME_FORMAT}}"
    if with_offset:
        local += f" {local_offset(value)}"
    return Text.assemble((f"{value:{TIME_FORMAT}}\n", style), (local, DIM))


def _remaining(seconds: int | None) -> str:
    """Show the time left, or how late a report is, to the minute.

    Args:
        seconds: The remaining seconds, or ``None``.

    Returns:
        Days, hours and minutes, such as ``1d 02h 05m late``.
    """
    if seconds is None:
        return ""
    days, minutes = divmod(abs(seconds) // SECONDS_PER_MINUTE, MINUTES_PER_DAY)
    hours, minutes = divmod(minutes, MINUTES_PER_HOUR)
    side = "late" if seconds < 0 else "left"
    return f"{days}d {hours:02}h {minutes:02}m {side}"
