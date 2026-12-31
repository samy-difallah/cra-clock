"""The ``validate`` command: check case folders against the contract."""

import typer
from rich.console import Console
from rich.padding import Padding
from rich.table import Table
from rich.text import Text

from cra_clock.case import CaseError, Problem, load_case
from cra_clock.cli.layout import DIM, open_console
from cra_clock.cli.options import EXIT_PROBLEMS, AnyCase, case_paths

VALID_STYLE = "green"
PROBLEM_STYLE = "bold red"
INDENT = 4
# "events.jsonl:9999", so that the messages of every case line up.
LOCATION_MIN_WIDTH = 17


def validate_command(ctx: typer.Context, case: AnyCase = None) -> None:
    """Check case.yaml and events.jsonl, and show each problem found.

    Args:
        ctx: The context, holding ``--root``.
        case: The case ID; every folder under the root when not given.

    Raises:
        typer.Exit: With ``EXIT_PROBLEMS`` when a problem is found.
    """
    paths = case_paths(ctx, case)
    console = open_console()
    failed = 0
    for path in paths:
        problems: list[Problem] = []
        try:
            load_case(path)
        except CaseError as error:
            failed += 1
            problems = error.problems
        _print_case(console, path.name, problems)
    _print_summary(len(paths), failed)
    if failed:
        raise typer.Exit(EXIT_PROBLEMS)


def _print_case(console: Console, name: str, problems: list[Problem]) -> None:
    """Print whether a case is valid, then its problems.

    Args:
        console: Where to print.
        name: The name of the case folder.
        problems: The problems found, none when the case is valid.
    """
    if not problems:
        console.print(
            Text.assemble(
                ("✓ ", VALID_STYLE), (name, "bold"), ("  no problem", DIM)
            )
        )
        return
    count = len(problems)
    console.print(
        Text.assemble(
            ("✗ ", PROBLEM_STYLE),
            (name, "bold"),
            (f"  {count} problem{'' if count == 1 else 's'}", "red"),
        )
    )
    # A grid, so that a long message wraps under itself.
    grid = Table.grid(padding=(0, 2, 0, 0))
    grid.add_column(min_width=LOCATION_MIN_WIDTH, no_wrap=True, style="cyan")
    grid.add_column(overflow="fold")
    for problem in problems:
        grid.add_row(_location(problem), _message(problem))
    console.print(Padding(grid, (0, 0, 0, INDENT)))


def _location(problem: Problem) -> Text:
    """Show where a problem is, relative to the case folder.

    Args:
        problem: The problem.

    Returns:
        The file name and the line when known, such as ``case.yaml:14``.
    """
    file = "" if problem.file is None else problem.file.name
    return Text(file if problem.line is None else f"{file}:{problem.line}")


def _message(problem: Problem) -> Text:
    """Show what is wrong, as plain text, never as Rich markup.

    Args:
        problem: The problem.

    Returns:
        The field when known, then the message.
    """
    if problem.field is None:
        return Text(problem.message)
    return Text.assemble((problem.field, "bold"), f": {problem.message}")


def _print_summary(checked: int, failed: int) -> None:
    """Sum up the check on stderr, stdout holding only the result.

    Args:
        checked: The number of cases checked.
        failed: How many of them have problems.
    """
    summary = Text.assemble(
        (f"{checked} case{'' if checked == 1 else 's'} checked", "bold")
    )
    if failed:
        summary.append("  ·  ")
        summary.append(f"{failed} with problems", style=PROBLEM_STYLE)
    elif checked:
        summary.append("  ·  ")
        summary.append("all valid", style=VALID_STYLE)
    console = open_console(stderr=True)
    if checked:
        console.print()
    console.print(summary)
