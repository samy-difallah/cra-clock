"""Generate the terminal images of the README.

Runs the real commands at fixed times and in the zone of Paris, ``status``
and ``draft`` on a copy of the example cases, and writes what they show as
SVG files into ``docs/assets/terminal/``. The images change only with the
output of the commands or with Rich: run this again when a command shows
something else, and review the result.
"""

import io
import os
import shlex
import shutil
import tempfile
import time
from contextlib import chdir, redirect_stderr, redirect_stdout
from datetime import datetime
from pathlib import Path
from unittest.mock import patch

from rich.console import Console
from rich.text import Text

from cra_clock.cli import app

DOCS_DIR = Path(__file__).resolve().parent.parent / "docs"
IMAGES_DIR = DOCS_DIR / "assets" / "terminal"
WIDTH = 80
ENVIRONMENT = {
    # As in the example tests: no time zone database is needed.
    "TZ": "CET-1CEST,M3.5.0,M10.5.0/3",
    "COLUMNS": str(WIDTH),
    "TERM": "xterm-256color",
    "COLORTERM": "truecolor",
}

# When the example cases are shown: the notification of 2026-0002 is due soon.
NOW = "2026-12-01T09:00:00Z"

# Each image: the commands it shows, each with the time it is run at.
OPEN = [
    (
        "2026-11-23T13:20:00Z",
        "cra-clock open --kind vulnerability \\\n"
        '  --title "Remote code execution in the update service" \\\n'
        "  --aware-at 2026-11-23T14:05:00+01:00 \\\n"
        "  --vulnerability CVE-2026-1234",
    ),
    (
        "2026-11-23T16:00:00Z",
        "cra-clock record 2026-0001 decision --reported \\\n"
        '  --rationale "Exploited in the wild."',
    ),
    (
        "2026-11-24T09:30:00Z",
        "cra-clock record 2026-0001 filed early-warning --reference SRP-1001",
    ),
]
STATUS = [(NOW, "cra-clock status")]
DRAFT = [(NOW, "cra-clock draft 2026-0002 notification")]


class Terminal(io.StringIO):
    """A text buffer that commands colour their output for."""

    def isatty(self) -> bool:
        """Pass for a terminal.

        Returns:
            Always true.
        """
        return True


def run(command: str, now: str) -> str:
    """Run a command in this process, at a given time.

    Args:
        command: The command line, starting with ``cra-clock``.
        now: What the command reads on the clock.

    Returns:
        The command after a prompt, then its output, stderr included.
    """
    terminal = Terminal()
    # Unlike a shell, shlex keeps the newline of a continued line.
    args = shlex.split(command.replace("\\\n", ""))[1:]
    with (
        patch(
            f"cra_clock.cli.{args[0]}.current_time",
            return_value=datetime.fromisoformat(now),
        ),
        redirect_stdout(terminal),
        redirect_stderr(terminal),
    ):
        app(args, standalone_mode=False)
    return f"$ {command}\n{terminal.getvalue().rstrip()}"


def render(commands: list[tuple[str, str]]) -> str:
    """Run commands and draw them, with their output, as one image.

    Args:
        commands: The time and the command line of each.

    Returns:
        The SVG document.
    """
    console = Console(record=True, file=io.StringIO(), width=WIDTH)
    session = "\n\n".join(run(command, now) for now, command in commands)
    console.print(Text.from_ansi(session))
    return console.export_svg(title="cra-clock")


def main() -> None:
    """Write every image."""
    IMAGES_DIR.mkdir(parents=True, exist_ok=True)
    with (
        patch.dict(os.environ, ENVIRONMENT),
        tempfile.TemporaryDirectory() as folder,
        chdir(folder),
    ):
        os.environ.pop("NO_COLOR", None)
        time.tzset()
        images = {"open": render(OPEN)}
        # ``draft`` writes into the case folders: work on a copy.
        shutil.rmtree("cases")
        shutil.copytree(DOCS_DIR / "examples", "cases")
        images |= {"status": render(STATUS), "draft": render(DRAFT)}
    for name, svg in images.items():
        (IMAGES_DIR / f"{name}.svg").write_text(svg, encoding="utf-8")


if __name__ == "__main__":
    main()
