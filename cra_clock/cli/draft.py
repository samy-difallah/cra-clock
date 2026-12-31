"""The ``draft`` command: write a report draft and show it."""

from datetime import datetime
from pathlib import Path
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
    local_offset,
    open_console,
    print_disclaimer,
    print_heading,
)
from cra_clock.cli.options import (
    EXIT_PROBLEMS,
    FORMAT_METAVAR,
    CaseId,
    Format,
    ReportName,
    case_path,
    current_time,
    fail,
    fail_file,
)
from cra_clock.models import DraftField, Report, ReportDraft, Requirement
from cra_clock.reports import (
    CHOICE_FIELDS,
    TIME_FIELDS,
    build_draft,
    write_draft,
)

MISSING_STYLE = "bold red"
MISSING_SECTION = "Missing"
# In the order shown, after the missing fields.
SECTIONS = {
    Requirement.REQUIRED: "Required",
    Requirement.REQUIRED_IF_AVAILABLE: "Required if available",
    Requirement.COPIED: "Copied from the previous report",
    Requirement.OPTIONAL: "Optional",
}
# Fixed, so that every draft lines up; the values take the rest, 80 columns
# in all at least.
SRP_WIDTH = 4
FIELD_WIDTH = 34
VALUE_MIN_WIDTH = 36


def draft_command(
    ctx: typer.Context,
    case: CaseId,
    report: Annotated[
        ReportName,
        typer.Argument(
            metavar="REPORT",
            help="The report to draft: early-warning, notification or"
            " final-report.",
        ),
    ],
    output_format: Annotated[
        Format,
        typer.Option(
            "--format",
            metavar=FORMAT_METAVAR,
            help="How to show the draft.",
        ),
    ] = Format.TABLE,
) -> None:
    """Write a report draft to reports/ and show it, missing fields first.

    Args:
        ctx: The context, holding ``--root``.
        case: The case ID.
        report: The report to draft.
        output_format: A table, or the JSON written to the file.

    Raises:
        typer.Exit: With ``EXIT_PROBLEMS`` when required fields are
            missing, the draft being written and shown all the same,
            or when it cannot be written.
    """
    try:
        folder = load_case(case_path(ctx, case))
    except CaseError as error:
        fail(error)
    draft = build_draft(
        folder, Report(report.replace("-", "_")), current_time()
    )
    try:
        path = write_draft(folder, draft)
    except OSError as error:
        fail_file("write", error)
    if output_format is Format.JSON:
        typer.echo(draft.model_dump_json(indent=2))
        _print_path(path)
    else:
        console = open_console()
        _print_draft(console, draft)
        _print_path(path)
        print_disclaimer(console)
    if draft.missing:
        raise typer.Exit(EXIT_PROBLEMS)


def _print_path(path: Path) -> None:
    """Tell on stderr where the draft was written.

    Args:
        path: The draft file.
    """
    typer.secho(f"Written to {path}", dim=True, err=True)


def _print_draft(console: Console, draft: ReportDraft) -> None:
    """Print a draft: heading, what is missing, then every field.

    Args:
        console: Where to print.
        draft: The draft.
    """
    count = len(draft.missing)
    sub = Text.assemble(
        (f"{draft.kind} · SRP glossary {draft.srp_glossary_version} · ", DIM),
        (
            f"{count} required field{'' if count == 1 else 's'} missing",
            MISSING_STYLE,
        )
        if count
        else ("complete: no required field missing", "green"),
    )
    title = f"{REPORT_LABELS[draft.report]} draft"
    print_heading(console, draft.case_id, title, sub)
    console.print(_table(draft))


def _table(draft: ReportDraft) -> Table:
    """Lay out the fields by section, missing ones first.

    Args:
        draft: The draft.

    Returns:
        The table: in each section, one row per field, in SRP order.
    """
    table = Table(box=box.SIMPLE_HEAD, pad_edge=False, show_edge=False)
    table.add_column("SRP", width=SRP_WIDTH, style=DIM)
    table.add_column("Field", width=FIELD_WIDTH)
    # Folded, never cut: Rich shortens a long URL by default.
    table.add_column("Value", min_width=VALUE_MIN_WIDTH, overflow="fold")
    sections: dict[str, list[DraftField]] = {
        name: [] for name in (MISSING_SECTION, *SECTIONS.values())
    }
    for field in draft.fields:
        # Not by SRP ID: the two rows of i31 share theirs.
        missing = (
            field.requirement is Requirement.REQUIRED and field.value is None
        )
        name = MISSING_SECTION if missing else SECTIONS[field.requirement]
        sections[name].append(field)
    for name, fields in sections.items():
        if not fields:
            continue
        if table.row_count:
            table.add_row()
        style = MISSING_STYLE if name == MISSING_SECTION else "bold"
        table.add_row("", Text(name, style=style))
        for field in fields:
            table.add_row(field.srp_id, field.name, _value(field))
    return table


def _value(field: DraftField) -> Text:
    """Show a value as plain text, never as Rich markup.

    Args:
        field: The draft field.

    Returns:
        The value, a choice as the SRP form labels it, a time in UTC then
        in the machine's zone; what to do when there is none.
    """
    value = field.value
    if value is None:
        if field.requirement is Requirement.REQUIRED:
            return Text("missing", style=MISSING_STYLE)
        if field.requirement is Requirement.REQUIRED_IF_AVAILABLE:
            return Text("fill in if available", style="yellow")
        return Text("—", style=DIM)
    if isinstance(value, bool):
        return Text("Yes" if value else "No")
    if isinstance(value, list):
        return Text(", ".join(value))
    if field.name in CHOICE_FIELDS:
        return Text(value.replace("_", " ").capitalize())
    if field.srp_id in TIME_FIELDS:
        time = datetime.fromisoformat(value)
        # To the second or finer, as given: it is copied into the SRP form.
        return Text.assemble(
            f"{time.replace(tzinfo=None)} UTC\n",
            (
                f"{time.astimezone():%Y-%m-%d %H:%M:%S}"
                f" local {local_offset(time)}",
                DIM,
            ),
        )
    return Text(value)
