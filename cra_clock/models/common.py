"""Building blocks shared by every model of the data contract."""

import re
from datetime import UTC, datetime
from enum import StrEnum
from importlib.metadata import version
from typing import Annotated

from pydantic import (
    AfterValidator,
    AwareDatetime,
    BaseModel,
    BeforeValidator,
    ConfigDict,
    Field,
    SerializerFunctionWrapHandler,
    StrictStr,
    model_serializer,
    model_validator,
)
from pydantic.json_schema import SkipJsonSchema
from pydantic_core import PydanticCustomError

SCHEMA_VERSION = "0.1.0"
CRA_CLOCK_VERSION = version("cra-clock")

# Field limits of the SRP glossary, version SRP_GLOSSARY_VERSION:
# https://www.enisa.europa.eu/topics/product-security/single-reporting-platform-srp/cra-srp-glossary2
SRP_GLOSSARY_VERSION = "1.8"
SRP_SHORT_TEXT_LIMIT = 255
SRP_MEASURES_LIMIT = 2000
SRP_NARRATIVE_LIMIT = 4000
SRP_MALICIOUS_ACTOR_LIMIT = 100

# ISO 3166-1 alpha-2 codes, so Greece is GR, not the EU's own EL:
# https://european-union.europa.eu/principles-countries-history/eu-countries_en
EU_MEMBER_STATES = frozenset(
    {
        "AT",
        "BE",
        "BG",
        "CY",
        "CZ",
        "DE",
        "DK",
        "EE",
        "ES",
        "FI",
        "FR",
        "GR",
        "HR",
        "HU",
        "IE",
        "IT",
        "LT",
        "LU",
        "LV",
        "MT",
        "NL",
        "PL",
        "PT",
        "RO",
        "SE",
        "SI",
        "SK",
    }
)

# Case IDs take the year as four digits, and the latest deadline computed
# from a time, a month later, must still be a date Python can hold.
_EARLIEST_TIME = datetime(1000, 1, 1, tzinfo=UTC)
_LATEST_TIME = datetime(9999, 1, 1, tzinfo=UTC)
YEAR_ERROR = "timestamp_year"
"""The Pydantic error type of a timestamp whose year is out of range."""

# Uppercase T and Z only, as cra-clock writes them; the offset is required.
_RFC3339 = re.compile(
    r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(\.\d+)?(Z|[+-]\d{2}:\d{2})"
)

Absent = SkipJsonSchema[None]
"""Marks an optional field: absent, never ``null``, in the contract."""


def _parse_timestamp(value: object) -> object:
    """Parse an RFC 3339 string; let a ``datetime`` through unchanged.

    YAML gives a ``datetime`` for an unquoted timestamp and a string for
    a quoted one; JSON always gives a string.

    Args:
        value: The raw input.

    Returns:
        The parsed ``datetime``, or ``value`` itself when it already is
        one.

    Raises:
        ValueError: When ``value`` is neither a ``datetime`` nor an RFC
            3339 string with ``Z`` or an offset.
    """
    if isinstance(value, datetime):
        return value
    if isinstance(value, str) and _RFC3339.fullmatch(value):
        return datetime.fromisoformat(value)
    msg = "expected an RFC 3339 timestamp with Z or an offset"
    raise ValueError(msg)


def _to_utc(value: datetime) -> datetime:
    """Convert an aware timestamp to UTC.

    Args:
        value: A timezone-aware timestamp.

    Returns:
        The same instant in UTC.

    Raises:
        PydanticCustomError: When its UTC year is out of range.
    """
    # Before the conversion, which overflows in the years 1 and 9999.
    if not _EARLIEST_TIME <= value < _LATEST_TIME:
        raise PydanticCustomError(
            YEAR_ERROR, "the year must be between 1000 and 9998, in UTC"
        )
    return value.astimezone(UTC)


Timestamp = Annotated[
    AwareDatetime,
    BeforeValidator(_parse_timestamp),
    AfterValidator(_to_utc),
]
"""An RFC 3339 timestamp with its offset, stored in UTC; naive rejected."""

ShortText = Annotated[StrictStr, Field(max_length=SRP_SHORT_TEXT_LIMIT)]
"""Free text within the SRP's 255-character limit."""

MeasuresText = Annotated[StrictStr, Field(max_length=SRP_MEASURES_LIMIT)]
"""Free text within the SRP's 2000-character limit."""

NarrativeText = Annotated[StrictStr, Field(max_length=SRP_NARRATIVE_LIMIT)]
"""Free text within the SRP's 4000-character limit."""


class Kind(StrEnum):
    """What the case reports: field 1 of the SRP."""

    VULNERABILITY = "vulnerability"
    INCIDENT = "incident"


class Report(StrEnum):
    """The three reports of a case, in filing order."""

    EARLY_WARNING = "early_warning"
    NOTIFICATION = "notification"
    FINAL_REPORT = "final_report"


class Decision(StrEnum):
    """The recorded decision on whether the case is reported."""

    REPORTED = "reported"
    NOT_REPORTED = "not_reported"


def is_empty(value: object) -> bool:
    """Tell whether a value counts as not provided.

    Args:
        value: The raw input.

    Returns:
        True for ``None`` and for text that is empty or only spaces.
    """
    return value is None or (isinstance(value, str) and not value.strip())


class ContractModel(BaseModel):
    """Base of every model: unknown fields rejected, absent never null.

    Scalars use Pydantic's strict types (``StrictStr``, ``StrictBool``,
    ``StrictInt``) rather than ``strict=True``, which would also reject
    enum values given as plain strings, as YAML gives them.
    """

    model_config = ConfigDict(
        extra="forbid",
        serialize_by_alias=True,
        validate_by_alias=True,
        validate_by_name=False,
    )

    @model_validator(mode="before")
    @classmethod
    def _drop_empty_values(cls, data: object) -> object:
        """Treat an empty value as a missing one, as the contract says.

        Args:
            data: The raw input.

        Returns:
            The input without its ``None`` and blank values.
        """
        if isinstance(data, dict):
            return {k: v for k, v in data.items() if not is_empty(v)}
        return data

    @model_serializer(mode="wrap")
    def _drop_absent_values(
        self, handler: SerializerFunctionWrapHandler
    ) -> dict[str, object]:
        """Leave absent fields out of the output instead of writing null.

        Args:
            handler: Pydantic's default serializer.

        Returns:
            The serialized fields without the ``None`` ones.
        """
        return {k: v for k, v in handler(self).items() if v is not None}


def has_major_version(value: str) -> str:
    """Check that a document's ``schema_version`` matches cra-clock's.

    Args:
        value: The ``schema_version`` of the document.

    Returns:
        ``value``, unchanged.

    Raises:
        ValueError: When the major version differs from the one of
            ``SCHEMA_VERSION``.
    """
    major = SCHEMA_VERSION.split(".", 1)[0]
    if not re.fullmatch(rf"{major}\.\d+\.\d+", value):
        msg = f"schema_version must be {major}.x.y, got {value!r}"
        raise ValueError(msg)
    return value


SchemaVersion = Annotated[StrictStr, AfterValidator(has_major_version)]
"""The ``schema_version`` of a document, same major as cra-clock's."""
