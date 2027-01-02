"""Event lines of ``events.jsonl``: the timeline, written by cra-clock."""

from enum import StrEnum
from typing import Annotated, Literal, Self

from pydantic import (
    Field,
    StrictBool,
    StrictInt,
    StrictStr,
    TypeAdapter,
    model_validator,
)

from cra_clock.models.common import (
    Absent,
    ContractModel,
    Report,
    Timestamp,
)

Seq = Annotated[StrictInt, Field(ge=1)]
"""The position of an event line in its file, from 1."""


class EventType(StrEnum):
    """The kinds of event a case timeline holds."""

    OPENED = "opened"
    DECISION = "decision"
    FIX_AVAILABLE = "fix_available"
    FILED = "filed"
    RETRACTED = "retracted"


class _EventBase(ContractModel):
    """The fields every event line carries."""

    seq: Seq
    type: EventType
    at: Timestamp
    recorded_at: Timestamp
    by: StrictStr | Absent = None

    @model_validator(mode="before")
    @classmethod
    def _drop_empty_values(cls, data: object) -> object:
        """Keep text made only of spaces, which ``record_event`` refuses.

        A timeline written before 0.1.5 may hold such a rationale: it is
        never edited, so it must stay readable.

        Args:
            data: The raw input.

        Returns:
            The input without its ``None`` and empty-string values.
        """
        if isinstance(data, dict):
            return {k: v for k, v in data.items() if v is not None and v != ""}
        return data

    @model_validator(mode="after")
    def _not_recorded_before_it_happened(self) -> Self:
        """Reject a fact dated after the moment it was recorded.

        Returns:
            The event, unchanged.

        Raises:
            ValueError: When ``at`` is later than ``recorded_at``.
        """
        if self.at > self.recorded_at:
            msg = "at must not be later than recorded_at"
            raise ValueError(msg)
        return self


class OpenedEvent(_EventBase):
    """The case was opened; ``at`` is the time of ``open``."""

    type: Literal[EventType.OPENED]


class DecisionEvent(_EventBase):
    """A person decided whether the case is reported, and why."""

    type: Literal[EventType.DECISION]
    reported: StrictBool
    rationale: StrictStr


class FixAvailableEvent(_EventBase):
    """A corrective or mitigating measure became available."""

    type: Literal[EventType.FIX_AVAILABLE]


class FiledEvent(_EventBase):
    """A report was filed on the SRP."""

    type: Literal[EventType.FILED]
    report: Report
    reference: StrictStr | Absent = None


class RetractedEvent(_EventBase):
    """Cancels an earlier event, which stays in the file."""

    type: Literal[EventType.RETRACTED]
    retracts: Seq

    @model_validator(mode="after")
    def _retracts_an_earlier_event(self) -> Self:
        """Reject a retraction of itself or of a later line.

        Returns:
            The event, unchanged.

        Raises:
            ValueError: When ``retracts`` is not lower than ``seq``.
        """
        if self.retracts >= self.seq:
            msg = "retracts must be the seq of an earlier event"
            raise ValueError(msg)
        return self


Event = Annotated[
    OpenedEvent
    | DecisionEvent
    | FixAvailableEvent
    | FiledEvent
    | RetractedEvent,
    Field(discriminator="type"),
]
"""One line of ``events.jsonl``, told apart by its ``type``."""

EVENT_ADAPTER: TypeAdapter[Event] = TypeAdapter(Event)
"""Validates and serializes one event line."""
