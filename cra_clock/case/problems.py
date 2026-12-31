"""Problems found in a case folder, with their file, line and field."""

from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from pydantic import ValidationError
from pydantic_core import ErrorDetails

FieldPath = tuple[str | int, ...]
"""The keys and indexes leading to a field: ``("product", "name")``."""


@dataclass(frozen=True)
class Problem:
    """One problem of a case folder, located as precisely as known."""

    file: Path | None
    message: str
    line: int | None = None
    field: str | None = None

    def __str__(self) -> str:
        """Format the problem as ``file:line: field: message``.

        Returns:
            The problem on one line, without its unknown parts.
        """
        where = None if self.file is None else str(self.file)
        if where is not None and self.line is not None:
            where = f"{where}:{self.line}"
        return ": ".join(
            part
            for part in (where, self.field, self.message)
            if part is not None
        )


class CaseError(ValueError):
    """A case folder, or a change to it, breaks the data contract."""

    def __init__(self, problems: list[Problem]) -> None:
        """Hold every problem found.

        Args:
            problems: The problems, in the order they were found.
        """
        super().__init__("\n".join(map(str, problems)))
        self.problems = problems


def field_path(data: object, error: ErrorDetails) -> FieldPath:
    """Keep the keys and indexes of an error location that are fields.

    Pydantic also puts the union branches it tried in ``loc``
    (``constrained-str``, ``function-after[...]``, a model name); those
    are not in the input, so following the input drops them.

    Args:
        data: The validated input, as parsed from YAML or JSON.
        error: One error of the ``ValidationError``.

    Returns:
        The path of the field in the input.
    """
    loc = error["loc"]
    path: list[str | int] = []
    for position, segment in enumerate(loc):
        if (isinstance(data, dict) and segment in data) or (
            isinstance(data, list)
            and isinstance(segment, int)
            and 0 <= segment < len(data)
        ):
            data = data[segment]
        elif not (position == len(loc) - 1 and error["type"] == "missing"):
            continue
        path.append(segment)
    return tuple(path)


def validation_errors(
    error: ValidationError, data: object
) -> list[tuple[FieldPath, str, str]]:
    """List the field path, message and type of each error, without noise.

    ``none_required`` errors are dropped: ``null`` and empty values are
    removed before validation, so the ``None`` branch of an optional
    field never matches and only repeats the real error.

    Args:
        error: The error raised by Pydantic.
        data: The validated input.

    Returns:
        The distinct ``(path, message, type)`` triples, in Pydantic's
        order.
    """
    found: dict[tuple[FieldPath, str, str], None] = {}
    for detail in error.errors():
        if detail["type"] != "none_required":
            message = detail["msg"].removeprefix("Value error, ")
            found[field_path(data, detail), message, detail["type"]] = None
    return list(found)


def rfc3339(at: datetime) -> str:
    """Write a time in a message as the contract stores it.

    Args:
        at: The time, in UTC.

    Returns:
        ``2026-11-23T13:05:00Z``.
    """
    return at.isoformat().replace("+00:00", "Z")


def dotted(path: FieldPath) -> str | None:
    """Join a field path with dots, as problems show it.

    Args:
        path: The field path.

    Returns:
        ``product.components.0``, or ``None`` for the whole document.
    """
    return ".".join(map(str, path)) or None
