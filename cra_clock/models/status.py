"""The status document: every deadline of every case at a given time."""

from enum import StrEnum

from pydantic import AwareDatetime, StrictInt, StrictStr

from cra_clock.models.case import CaseId
from cra_clock.models.common import (
    Absent,
    ContractModel,
    Decision,
    Kind,
    Report,
    SchemaVersion,
    Timestamp,
)
from cra_clock.models.drafts import SrpId


class RuleId(StrEnum):
    """The deadline rules of §4 of the design."""

    EARLY_WARNING_24H = "early_warning.24h"
    NOTIFICATION_72H = "notification.72h"
    FINAL_REPORT_VULNERABILITY_14D = "final_report.vulnerability.14d"
    FINAL_REPORT_INCIDENT_1M = "final_report.incident.1m"


class Trigger(StrEnum):
    """The recorded fact that starts a deadline."""

    AWARE_AT = "aware_at"
    FIX_AVAILABLE = "fix_available"
    NOTIFICATION_FILED = "notification_filed"


class State(StrEnum):
    """The state of a deadline at a given time."""

    WAITING = "waiting"
    OPEN = "open"
    DUE_SOON = "due_soon"
    OVERDUE = "overdue"
    FILED_ON_TIME = "filed_on_time"
    FILED_LATE = "filed_late"
    NOT_REQUIRED = "not_required"


class Flag(StrEnum):
    """What a case still lacks, in the order the status lists them."""

    DECISION_MISSING = "decision_missing"
    FIX_NOT_RECORDED = "fix_not_recorded"
    FIELDS_MISSING = "fields_missing"
    FILED_LATE = "filed_late"


class Deadline(ContractModel):
    """One report's deadline; times absent while ``waiting``."""

    rule_id: RuleId
    report: Report
    trigger: Trigger
    trigger_at: Timestamp | Absent = None
    # Computed in UTC, not recorded: it may pass the years of a Timestamp.
    due_at: AwareDatetime | Absent = None
    state: State
    remaining_seconds: StrictInt | Absent = None
    filed_at: Timestamp | Absent = None
    missing: list[SrpId]


class CaseStatus(ContractModel):
    """The status of one case: its decision, deadlines and flags."""

    case_id: CaseId
    kind: Kind
    title: StrictStr
    aware_at: Timestamp
    decision: Decision | Absent = None
    deadlines: list[Deadline]
    next: RuleId | Absent = None
    flags: list[Flag]


class StatusDocument(ContractModel):
    """The status of every case, computed at ``generated_at``."""

    schema_version: SchemaVersion
    generated_at: Timestamp
    cra_clock_version: StrictStr
    cases: list[CaseStatus]
