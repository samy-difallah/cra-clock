"""The ``draft`` command: write a report draft and show it."""

from datetime import UTC, datetime
from enum import StrEnum
from typing import Annotated

import typer
from rich.console import Console
from rich.table import Table
from rich.text import Text

from cra_clock.case import CaseError, load_case
from cra_clock.cli.options import (
    DISCLAIMER,
    EXIT_PROBLEMS,
    CaseId,
    ReportName,
    fail,
    root_of,
)
from cra_clock.models import DraftField, Report, ReportDraft, Requirement
from cra_clock.reports import TIME_FIELDS, build_draft, write_draft


class Format(StrEnum):
    """How a command shows its result."""

    TABLE = "table"
    JSON = "json"


def draft_command(
    ctx: typer.Context,
    case: CaseId,
    report: Annotated[ReportName, typer.Argument(help="The report to draft.")],
    output_format: Annotated[
        Format, typer.Option("--format", help="How to show the draft.")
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
            missing; the draft is written and shown all the same.
    """
    try:
        folder = load_case(root_of(ctx) / case)
    except CaseError as error:
        fail(error)
    draft = build_draft(
        folder, Report(report.replace("-", "_")), datetime.now(UTC)
    )
    path = write_draft(folder, draft)
    if output_format is Format.JSON:
        typer.echo(draft.model_dump_json(indent=2))
    else:
        Console().print(_table(draft))
        typer.echo(DISCLAIMER)
    typer.echo(f"written to {path}", err=True)
    if draft.missing:
        raise typer.Exit(EXIT_PROBLEMS)


def _table(draft: ReportDraft) -> Table:
    """Lay out a draft: missing fields, then reminders, then the rest.

    Args:
        draft: The draft.

    Returns:
        One row per field, values as plain text, never as Rich markup.
    """
    table = Table(
        title=f"{draft.case_id} {draft.report} draft ({draft.kind})",
        caption=f"{len(draft.missing)} required field(s) missing",
    )
    for column in ("SRP", "Field", "Requirement", "Value"):
        table.add_column(column)
    missing = set(draft.missing)

    def order(field: DraftField) -> int:
        """Rank missing fields first, then empty "if available" ones."""
        if field.srp_id in missing:
            return 0
        if (
            field.requirement is Requirement.REQUIRED_IF_AVAILABLE
            and field.value is None
        ):
            return 1
        return 2

    for field in sorted(draft.fields, key=order):
        table.add_row(
            field.srp_id,
            field.name,
            field.requirement.replace("_", " "),
            _value(field, field.srp_id in missing),
        )
    return table


def _value(field: DraftField, missing: bool) -> Text:
    """Show a value as plain text; times also in the machine's zone.

    Args:
        field: The draft field.
        missing: Whether the field is required and has no value.

    Returns:
        The cell, styled only for a missing or reminder field.
    """
    value = field.value
    if value is None:
        if missing:
            return Text("missing", style="bold red")
        if field.requirement is Requirement.REQUIRED_IF_AVAILABLE:
            return Text("fill in if available", style="yellow")
        return Text("")
    if isinstance(value, bool):
        return Text("yes" if value else "no")
    if isinstance(value, list):
        return Text(", ".join(value))
    if field.srp_id in TIME_FIELDS:
        local = datetime.fromisoformat(value).astimezone()
        return Text(f"{value} ({local:%Y-%m-%d %H:%M %z} local)")
    return Text(value)
