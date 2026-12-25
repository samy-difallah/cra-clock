"""Report drafts and the SRP field mapping."""

from cra_clock.reports.drafts import REPORTS_DIR, build_draft, write_draft
from cra_clock.reports.fields import (
    CHOICE_FIELDS,
    SRP_FIELDS,
    TIME_FIELDS,
    SrpField,
)

__all__ = [
    "CHOICE_FIELDS",
    "REPORTS_DIR",
    "SRP_FIELDS",
    "TIME_FIELDS",
    "SrpField",
    "build_draft",
    "write_draft",
]
