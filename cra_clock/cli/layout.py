"""The layout every table output shares: console, headings, labels, times."""

import io
import sys
from datetime import datetime

from rich.console import Console
from rich.text import Text

from cra_clock.cli.options import DISCLAIMER
from cra_clock.models import Report

DIM = "dim"

REPORT_LABELS = {
    Report.EARLY_WARNING: "Early warning",
    Report.NOTIFICATION: "Notification",
    Report.FINAL_REPORT: "Final report",
}


def open_console() -> Console:
    """Return the console tables are printed on.

    Returns:
        A console on stdout, 80 columns wide when the output is piped.
    """
    # Piped output on Windows is often cp1252, which has no "▶": show "?"
    # there instead of failing.
    if isinstance(sys.stdout, io.TextIOWrapper):
        sys.stdout.reconfigure(errors="replace")
    return Console()


def print_heading(console: Console, name: str, title: str, sub: Text) -> None:
    """Print what a block is about: a bold line, then a detail line.

    Args:
        console: Where to print.
        name: What the block shows, such as a case ID.
        title: Its title, as plain text, never as Rich markup.
        sub: The details, already styled.
    """
    console.print(Text(f"{name}  {title}", style="bold"))
    console.print(sub)


def print_disclaimer(console: Console) -> None:
    """Print the disclaimer that ends a table output.

    Args:
        console: Where to print.
    """
    console.print()
    console.print(Text(DISCLAIMER, style=DIM))


def local_offset(value: datetime) -> str:
    """Return the offset of the machine's zone at a time.

    Args:
        value: An aware time; daylight saving time may change the offset.

    Returns:
        The offset, such as ``+01:00``.
    """
    return f"{value.astimezone():%:z}"
