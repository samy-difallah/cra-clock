"""cra-clock: case management for CRA Article 14 reporting.

cra-clock tracks a reporting case from the moment a manufacturer becomes
aware of an actively exploited vulnerability or a severe incident: the
deadlines that follow, the report drafts and the evidence that each step
happened on time. It records the decisions people make; it never decides
whether a case must be reported.
"""

from cra_clock.case import (
    CaseError,
    CaseFolder,
    load_case,
    open_case,
    record_event,
)
from cra_clock.clock import compute_status
from cra_clock.csirt import Csirt, find_csirt
from cra_clock.reports import build_draft

__all__ = [
    "CaseError",
    "CaseFolder",
    "Csirt",
    "build_draft",
    "compute_status",
    "find_csirt",
    "load_case",
    "open_case",
    "record_event",
]
