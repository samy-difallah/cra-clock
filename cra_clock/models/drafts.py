"""Report drafts, ``reports/<report>.json``: the SRP fields of a stage."""

from enum import StrEnum
from typing import Annotated

from pydantic import Field, StrictBool, StrictStr

from cra_clock.models.case import CaseId
from cra_clock.models.common import (
    Absent,
    ContractModel,
    Kind,
    Report,
    SchemaVersion,
    Timestamp,
)

SrpId = Annotated[StrictStr, Field(pattern=r"^[vi]?\d+a?$")]
"""An SRP field ID as the glossary writes it: ``7a``, ``v26a``, ``i31``."""


class Requirement(StrEnum):
    """How the SRP treats a field at a given stage."""

    REQUIRED = "required"
    OPTIONAL = "optional"
    REQUIRED_IF_AVAILABLE = "required_if_available"
    COPIED = "copied"


class DraftField(ContractModel):
    """One SRP field of a draft; ``value`` absent when not provided."""

    srp_id: SrpId
    name: StrictStr
    requirement: Requirement
    value: StrictStr | StrictBool | list[StrictStr] | Absent = None


class ReportDraft(ContractModel):
    """A report draft: every field of its stage and kind, in SRP order."""

    schema_version: SchemaVersion
    case_id: CaseId
    report: Report
    kind: Kind
    generated_at: Timestamp
    cra_clock_version: StrictStr
    srp_glossary_version: StrictStr
    fields: list[DraftField]
    missing: list[SrpId]
