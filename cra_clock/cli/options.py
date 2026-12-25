"""Options and helpers shared by the commands."""

from datetime import UTC, datetime, timedelta
from enum import StrEnum
from pathlib import Path
from typing import Annotated, NoReturn

import typer
from pydantic import TypeAdapter, ValidationError

from cra_clock.case import CaseError
from cra_clock.models import Timestamp

# Exit codes of §9 of the design; 2 is also Click's for usage errors.
EXIT_PROBLEMS = 1
EXIT_USAGE = 2

DISCLAIMER = (
    "cra-clock is not legal advice: it records the decisions people make"
    " and never decides whether a case must be reported."
)

_TIMESTAMP = TypeAdapter(Timestamp)


class Format(StrEnum):
    """How a command shows its result."""

    TABLE = "table"
    JSON = "json"


class ReportName(StrEnum):
    """A report, as the command line names it."""

    EARLY_WARNING = "early-warning"
    NOTIFICATION = "notification"
    FINAL_REPORT = "final-report"


def current_time() -> datetime:
    """Read the clock, the only place where cra-clock does.

    Returns:
        The current time in UTC, rounded up to a whole second.
    """
    now = datetime.now(UTC)
    if now.microsecond:
        # Never down: a late filing would show as on time (§9 of the design).
        now = now.replace(microsecond=0) + timedelta(seconds=1)
    return now


def parse_time(value: str) -> datetime:
    """Parse a time given on the command line, offset required.

    Args:
        value: RFC 3339 with an offset or ``Z``.

    Returns:
        The time in UTC.

    Raises:
        typer.BadParameter: When the time is malformed or has no offset.
    """
    try:
        return _TIMESTAMP.validate_python(value)
    except ValidationError as error:
        msg = (
            f"{value!r} is not RFC 3339 with an offset, such as"
            " 2026-11-23T14:05:00+01:00 or 2026-11-23T13:05:00Z"
        )
        raise typer.BadParameter(msg) from error


At = Annotated[
    datetime | None,
    typer.Option(
        parser=parse_time,
        metavar="TIME",
        help="When it happened, RFC 3339 with an offset; now if omitted.",
    ),
]
"""The ``--at`` option of ``record``."""

By = Annotated[
    str | None, typer.Option(metavar="NAME", help="Who records it.")
]
"""The ``--by`` option of ``record``."""

CaseId = Annotated[str, typer.Argument(metavar="CASE", help="The case ID.")]
"""The case argument, a folder name under the root."""


AnyCase = Annotated[
    str | None,
    typer.Argument(metavar="CASE", help="The case ID; every case if omitted."),
]
"""The optional case argument of ``status`` and ``validate``."""


def show_time(value: datetime, sep: str = " ") -> str:
    """Show a time in UTC, then in the machine's zone.

    Args:
        value: An aware time.
        sep: What separates the two, such as a line break in a cell.

    Returns:
        RFC 3339 in UTC, followed by the local time.
    """
    utc = _TIMESTAMP.dump_python(value, mode="json")
    return f"{utc}{sep}({value.astimezone():%Y-%m-%d %H:%M %z} local)"


def case_paths(ctx: typer.Context, case: str | None) -> list[Path]:
    """List the case folders a command reads.

    Args:
        ctx: The context, holding ``--root``.
        case: The case ID; every folder under the root when ``None``.

    Returns:
        The folder of that case, or every case folder, sorted.
    """
    root = root_of(ctx)
    if case is not None:
        return [root / case]
    if not root.is_dir():
        return []
    # Dot folders are not cases: a root kept in git holds .git.
    return sorted(
        path
        for path in root.iterdir()
        if path.is_dir() and not path.name.startswith(".")
    )


def root_of(ctx: typer.Context) -> Path:
    """Return the ``--root`` given before the command.

    Args:
        ctx: The context of the running command.

    Returns:
        The folder holding every case.
    """
    root: Path = ctx.find_root().obj
    return root


def fail(error: CaseError) -> NoReturn:
    """Show the problems on stderr and exit with ``EXIT_PROBLEMS``.

    Args:
        error: The problems found.

    Raises:
        typer.Exit: Always, with ``EXIT_PROBLEMS``.
    """
    for problem in error.problems:
        typer.echo(str(problem), err=True)
    raise typer.Exit(EXIT_PROBLEMS)
