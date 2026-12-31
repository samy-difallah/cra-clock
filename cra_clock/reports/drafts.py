"""Report drafts: the SRP fields of one report, filled from the case."""

from datetime import datetime
from enum import StrEnum
from pathlib import Path

from pydantic import TypeAdapter

from cra_clock.case import CaseFolder, write_atomic
from cra_clock.models import (
    CRA_CLOCK_VERSION,
    SCHEMA_VERSION,
    SRP_GLOSSARY_VERSION,
    DraftField,
    Report,
    ReportDraft,
    Requirement,
    Timestamp,
)
from cra_clock.reports.fields import SRP_FIELDS

REPORTS_DIR = "reports"

_TIMESTAMP = TypeAdapter(Timestamp)


def build_draft(
    folder: CaseFolder, report: Report, now: datetime
) -> ReportDraft:
    """Fill every SRP field of a report from the case and its events.

    Args:
        folder: The case, as loaded by ``load_case``.
        report: The report drafted.
        now: The ``generated_at`` of the draft.

    Returns:
        The draft: every field of that stage and kind, in SRP order, and
        the required ones still without a value.
    """
    kind = folder.case.kind
    fields = [
        DraftField(
            srp_id=srp.srp_id,
            name=srp.name,
            requirement=requirement,
            value=_plain(srp.value(folder)),
        )
        for srp in SRP_FIELDS
        if srp.kind in (None, kind)
        and srp.when(folder)
        and (requirement := srp.requirement(report)) is not None
    ]
    return ReportDraft(
        schema_version=SCHEMA_VERSION,
        case_id=folder.case.id,
        report=report,
        kind=kind,
        generated_at=now,
        cra_clock_version=CRA_CLOCK_VERSION,
        srp_glossary_version=SRP_GLOSSARY_VERSION,
        fields=fields,
        missing=[
            f.srp_id
            for f in fields
            if f.requirement is Requirement.REQUIRED and f.value is None
        ],
    )


def write_draft(folder: CaseFolder, draft: ReportDraft) -> Path:
    """Write a draft to ``reports/<report>.json``, replacing the last one.

    Args:
        folder: The case drafted.
        draft: The draft, from ``build_draft``.

    Returns:
        The file written.

    Raises:
        OSError: When it cannot be written.
    """
    path = folder.path / REPORTS_DIR / f"{draft.report.replace('_', '-')}.json"
    path.parent.mkdir(exist_ok=True)
    write_atomic(path, draft.model_dump_json(indent=2) + "\n")
    return path


def _plain(value: object) -> object:
    """Turn a case value into a draft value; empty ones become absent.

    Args:
        value: The raw value read from the case.

    Returns:
        Text, a flag or a list of text; ``None`` for an empty value.
    """
    if isinstance(value, datetime):
        return _TIMESTAMP.dump_python(value, mode="json")
    if isinstance(value, StrEnum):
        return value.value
    if value == "" or value == []:
        return None
    return value
