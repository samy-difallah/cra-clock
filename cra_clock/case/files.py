"""Writes that never leave a half-written file behind."""

import os
import secrets
import stat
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
    never a partial write. A new file gets the permissions the umask
    gives; a replaced one is never made more open than it was.

    Args:
        path: The file to write.
        text: Its whole content.

    Raises:
        OSError: When it cannot be written; the old file is then kept.
    """
    temporary = path.with_name(f".{path.name}.{secrets.token_hex(8)}.tmp")
    with _naming(path):
        mode = stat.S_IMODE(path.stat().st_mode) if path.exists() else 0o666
        # Not mkstemp: it always creates 0600, whatever the umask.
        fd = os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_EXCL, mode)
        try:
            with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as file:
                file.write(text)
                file.flush()
                os.fsync(file.fileno())
            temporary.replace(path)
        except BaseException:
            temporary.unlink(missing_ok=True)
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
