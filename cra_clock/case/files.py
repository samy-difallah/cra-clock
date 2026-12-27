"""Writes that never leave a half-written file behind."""

import os
import tempfile
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path


@contextmanager
def _naming(path: Path) -> Iterator[None]:
    """Make OS errors name the file meant.

    A full disk names no file, and an atomic write its temporary one.

    Args:
        path: The file being written.

    Raises:
        OSError: The error caught, with ``path`` as its ``filename``.
    """
    try:
        yield
    except OSError as error:
        raise OSError(error.errno, error.strerror, str(path)) from error


def write_atomic(path: Path, text: str) -> None:
    """Write a file through a temporary file in the same directory.

    The rename is atomic, so readers see the old file or the new one,
    never a partial write.

    Args:
        path: The file to write.
        text: Its whole content.

    Raises:
        OSError: When it cannot be written; the old file is then kept.
    """
    with _naming(path):
        fd, temporary = tempfile.mkstemp(
            dir=path.parent, prefix=f".{path.name}.", suffix=".tmp"
        )
        try:
            with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as file:
                file.write(text)
                file.flush()
                os.fsync(file.fileno())
            Path(temporary).replace(path)
        except BaseException:
            Path(temporary).unlink(missing_ok=True)
            raise


def append_line(path: Path, line: str) -> None:
    """Append one complete line to a file, flushed and synced.

    Args:
        path: The file to append to; created when missing.
        line: The line, without its newline.

    Raises:
        OSError: When it cannot be written.
    """
    with (
        _naming(path),
        path.open("a", encoding="utf-8", newline="\n") as file,
    ):
        file.write(line + "\n")
        file.flush()
        os.fsync(file.fileno())
