"""Options and helpers shared by the commands."""

import os
import re
import shlex
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from enum import StrEnum
from pathlib import Path
from typing import Annotated, NoReturn

import typer
from pydantic import TypeAdapter, ValidationError

from cra_clock.case import CaseError, Problem, rfc3339
from cra_clock.models import CASE_ID_PATTERN, YEAR_ERROR, Timestamp

# Exit codes of §9 of the design; 2 is also Click's for usage errors.
EXIT_PROBLEMS = 1
EXIT_USAGE = 2

DEFAULT_ROOT = Path("cases")
ERROR_PREFIX = "Error: "
TIME_EXAMPLE = "2026-11-23T14:05:00+01:00"

DISCLAIMER = (
    "cra-clock is not legal advice: it records the decisions people make"
    " and never decides whether a case must be reported."
)

_TIMESTAMP = TypeAdapter(Timestamp)


class Format(StrEnum):
    """How a command shows its result."""

    TABLE = "table"
    JSON = "json"


# Typer's own brackets around choices change between its versions.
FORMAT_METAVAR = f"[{'|'.join(Format)}]"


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
        typer.BadParameter: When the time is malformed, has no offset or
            has a year out of range.
    """
    try:
        return _TIMESTAMP.validate_python(value)
    except ValidationError as error:
        msg = (
            f"{value!r} is not RFC 3339 with an offset, such as"
            f" {TIME_EXAMPLE} or 2026-11-23T13:05:00Z"
        )
        [detail] = error.errors()
        if detail["type"] == YEAR_ERROR:
            msg = f"{value!r}: {detail['msg']}"
        elif _only_lacks_offset(value):
            msg = f"{value!r} has no offset; add one, such as +01:00 or Z"
        raise typer.BadParameter(msg) from error


def _only_lacks_offset(value: str) -> bool:
    """Tell whether a rejected time would be valid with an offset.

    Args:
        value: The time given.

    Returns:
        Whether adding ``Z`` makes it valid.
    """
    try:
        _TIMESTAMP.validate_python(f"{value}Z")
    except ValidationError:
        return False
    return True


def refuse_future(option: str, at: datetime, now: datetime) -> None:
    """Exit when a time given on the command line is still to come.

    Args:
        option: The option that gave it.
        at: The time given.
        now: The current time.

    Raises:
        typer.Exit: With ``EXIT_PROBLEMS`` when ``at`` is after ``now``.
    """
    if at > now:
        msg = f"{option} {rfc3339(at)} is in the future"
        fail(CaseError([Problem(None, msg)]))


At = Annotated[
    datetime | None,
    typer.Option(
        parser=parse_time,
        metavar="TIME",
        help="When it happened, with a UTC offset, such as"
        f" {TIME_EXAMPLE}; now if omitted.",
    ),
]
"""The ``--at`` option of ``record``."""

By = Annotated[
    str | None,
    typer.Option(
        metavar="NAME", help="The name of the person recording this."
    ),
]
"""The ``--by`` option of ``record``."""

CaseId = Annotated[
    str,
    typer.Argument(metavar="CASE", help="The case ID, such as 2026-0001."),
]
"""The case argument, a folder name under the root."""


AnyCase = Annotated[
    str | None,
    typer.Argument(
        metavar="CASE",
        help="The case ID, such as 2026-0001; every case if omitted.",
    ),
]
"""The optional case argument of ``status`` and ``validate``."""


def case_paths(ctx: typer.Context, case: str | None) -> list[Path]:
    """List the case folders a command reads.

    Args:
        ctx: The context, holding ``--root``.
        case: The case ID; every folder under the root when ``None``.

    Returns:
        The folder of that case, or every case folder, sorted.

    Raises:
        typer.Exit: With ``EXIT_USAGE`` when ``case`` is not a case ID,
            with ``EXIT_PROBLEMS`` when every case is asked for and the
            root does not exist or cannot be read.
    """
    if case is not None:
        return [case_path(ctx, case)]
    root = root_of(ctx)
    try:
        # Not Path.is_dir: since Python 3.14 it is false for a folder that
        # cannot be reached, which would hide its case.
        with os.scandir(root) as entries:
            # Dot folders are not cases: a root kept in git holds .git.
            return sorted(
                root / entry.name
                for entry in entries
                if entry.is_dir() and not entry.name.startswith(".")
            )
    except FileNotFoundError:
        fail_root(root, "does not exist")
    except NotADirectoryError:
        fail_root(root, "is not a folder")
    except OSError as error:
        fail_file("read", error)


def case_path(ctx: typer.Context, case: str) -> Path:
    """Return the folder of a case, always directly under the root.

    Args:
        ctx: The context, holding ``--root``.
        case: The CASE given on the command line.

    Returns:
        The case folder, which may not exist.

    Raises:
        typer.Exit: With ``EXIT_USAGE`` when ``case`` is not a case ID,
            such as a path, which could lead out of the root.
    """
    if not re.fullmatch(CASE_ID_PATTERN, case):
        msg = f"{case!r} is not a case ID, such as 2026-0001"
        print_problems(CaseError([Problem(None, msg)]))
        raise typer.Exit(EXIT_USAGE)
    return root_of(ctx) / case


def root_of(ctx: typer.Context) -> Path:
    """Return the ``--root`` given before the command.

    Args:
        ctx: The context of the running command.

    Returns:
        The folder holding every case.
    """
    root: Path = ctx.find_root().obj
    return root


def command_line(ctx: typer.Context, *args: str) -> str:
    """Write a cra-clock command that runs as copied.

    Args:
        ctx: The context, holding ``--root``.
        args: The command and its arguments.

    Returns:
        The command, with the ``--root`` in use unless it is the default.
    """
    root = root_of(ctx)
    options = [] if root == DEFAULT_ROOT else ["--root", str(root)]
    return shlex.join(["cra-clock", *options, *args])


def in_options(error: CaseError) -> CaseError:
    """Name the option at fault instead of the contract's field.

    Args:
        error: The problems of values given on the command line.

    Returns:
        The same problems, ``rationale`` being shown as ``--rationale``.
    """
    problems = [
        replace(
            p, message=p.message.replace("vulnerabilities", "--vulnerability")
        )
        if p.field is None
        else replace(p, field=_option(p.field))
        for p in error.problems
    ]
    return CaseError(problems)


def _option(field: str) -> str:
    """Return the option that gives a field.

    Args:
        field: The dotted path of the field.

    Returns:
        Its option; ``--vulnerability`` gives one item of a list.
    """
    name = field.split(".")[0]
    if name == "vulnerabilities":
        return "--vulnerability"
    return f"--{name.replace('_', '-')}"


def print_problems(error: CaseError, hint: str | None = None) -> None:
    """Show each problem on stderr, in the format of every error.

    Args:
        error: The problems found.
        hint: What to do about them, when known.
    """
    # Not wrapped here: a path or a command is copied whole.
    for problem in error.problems:
        typer.secho(
            ERROR_PREFIX, fg=typer.colors.RED, bold=True, nl=False, err=True
        )
        typer.echo(str(problem), err=True)
    if hint is not None:
        typer.secho(" " * len(ERROR_PREFIX) + hint, dim=True, err=True)


def fail(error: CaseError, hint: str | None = None) -> NoReturn:
    """Show the problems on stderr and exit with ``EXIT_PROBLEMS``.

    Args:
        error: The problems found.
        hint: What to do about them, when known.

    Raises:
        typer.Exit: Always, with ``EXIT_PROBLEMS``.
    """
    print_problems(error, hint)
    raise typer.Exit(EXIT_PROBLEMS)


def fail_root(root: Path, reason: str) -> NoReturn:
    """Show on stderr why the root holds no case, then exit.

    Args:
        root: The ``--root`` in use.
        reason: What is wrong with it, such as ``does not exist``.

    Raises:
        typer.Exit: Always, with ``EXIT_PROBLEMS``.
    """
    fail(
        CaseError([Problem(None, f"no case root: {root} {reason}")]),
        "give the folder of your cases with --root DIR",
    )


def fail_file(action: str, error: OSError) -> NoReturn:
    """Show on stderr which file failed and why, then exit.

    Args:
        action: What could not be done: ``read`` or ``write``.
        error: The error of the operating system, naming the file.

    Raises:
        typer.Exit: Always, with ``EXIT_PROBLEMS``.
    """
    reason = str(error.strerror).lower()
    msg = f"cannot {action} {error.filename}: {reason}"
    fail(CaseError([Problem(None, msg)]))
