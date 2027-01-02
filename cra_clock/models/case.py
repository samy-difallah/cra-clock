"""The case file, ``case.yaml``: the case as people describe it."""

import re
from datetime import datetime
from enum import StrEnum
from typing import Annotated, Self

from pydantic import (
    AfterValidator,
    Field,
    StrictBool,
    StrictStr,
    ValidationInfo,
    field_validator,
    model_validator,
)

from cra_clock.models.common import (
    EU_MEMBER_STATES,
    SRP_MALICIOUS_ACTOR_LIMIT,
    Absent,
    ContractModel,
    Kind,
    MeasuresText,
    NarrativeText,
    SchemaVersion,
    ShortText,
    Timestamp,
)

CASE_ID_PATTERN = r"^\d{4}-\d{4}$"
_VULNERABILITY_ID = re.compile(r"(CVE|EUVD)-\d{4}-\d+")

VULNERABILITY_ONLY_DETAILS = ("update_details", "malicious_actor")
INCIDENT_ONLY_DETAILS = (
    "suspected_malicious",
    "suspected_malicious_description",
    "mitigation_measures",
    "root_cause",
    "initial_assessment",
)


def _check_member_state(value: str) -> str:
    """Accept only the ISO code of an EU Member State.

    Args:
        value: An ISO 3166-1 alpha-2 code.

    Returns:
        ``value``, unchanged.

    Raises:
        ValueError: When ``value`` is not an EU Member State code.
    """
    if value not in EU_MEMBER_STATES:
        msg = f"{value!r} is not the ISO code of an EU Member State"
        raise ValueError(msg)
    return value


def _check_vulnerability_id(value: str) -> str:
    """Uppercase a CVE or EUVD ID and check its form.

    Args:
        value: A vulnerability ID, in any case.

    Returns:
        The ID in uppercase.

    Raises:
        ValueError: When the ID is neither a CVE nor an EUVD ID.
    """
    value = value.upper()
    if not _VULNERABILITY_ID.fullmatch(value):
        msg = f"{value!r} is neither a CVE nor an EUVD ID"
        raise ValueError(msg)
    return value


def _sorted_unique(values: list[str]) -> list[str]:
    """Sort a list and drop its duplicates, for a stable output.

    Args:
        values: The list as written in the case file.

    Returns:
        The distinct values, sorted.
    """
    return sorted(set(values))


CaseId = Annotated[StrictStr, Field(pattern=CASE_ID_PATTERN)]
"""A case ID, ``<year>-<seq>``: ``2026-0001``."""

MemberState = Annotated[StrictStr, AfterValidator(_check_member_state)]
"""An EU Member State, as an ISO 3166-1 alpha-2 code (``GR``)."""

VulnerabilityId = Annotated[ShortText, AfterValidator(_check_vulnerability_id)]
"""A CVE or EUVD ID, uppercased."""


class SourceType(StrEnum):
    """How the case came in."""

    SCANNER = "scanner"
    ADVISORY = "advisory"
    RESEARCHER = "researcher"
    MANUAL = "manual"


class Source(ContractModel):
    """How the case came in, with an optional free reference."""

    type: SourceType
    reference: StrictStr | Absent = None


class EstablishmentBasis(StrEnum):
    """The Article 14(7) ground that designates the coordinating CSIRT."""

    MAIN_ESTABLISHMENT = "main_establishment"
    AUTHORISED_REPRESENTATIVE = "authorised_representative"
    IMPORTER = "importer"
    DISTRIBUTOR = "distributor"
    MOST_USERS = "most_users"


class Establishment(ContractModel):
    """The outcome of the Article 14(7) choice, recorded by people."""

    basis: EstablishmentBasis
    member_state: MemberState


class Manufacturer(ContractModel):
    """The manufacturer: SRP field 4 and the Article 14(7) inputs."""

    name: StrictStr | Absent = None
    establishment: Establishment | Absent = None


class ProductType(StrEnum):
    """SRP field 8."""

    DEFAULT = "default"
    IMPORTANT = "important"
    CRITICAL = "critical"


class ProductClass(StrEnum):
    """SRP field 9, for important products only."""

    CLASS_I = "I"
    CLASS_II = "II"


class Product(ContractModel):
    """The product concerned: SRP fields 6 to 12."""

    name: ShortText
    version: ShortText
    additional_information: ShortText | Absent = None
    type: ProductType | Absent = None
    product_class: ProductClass | Absent = Field(default=None, alias="class")
    category: ShortText | Absent = None
    end_of_support: StrictBool | Absent = None
    components: list[ShortText] = Field(default_factory=list)

    @model_validator(mode="after")
    def _class_only_when_important(self) -> Self:
        """Reject a class on a product that is not important.

        Returns:
            The product, unchanged.

        Raises:
            ValueError: When ``class`` is given and ``type`` is not
                ``important``.
        """
        if (
            self.product_class is not None
            and self.type is not ProductType.IMPORTANT
        ):
            msg = "class is only allowed when type is important"
            raise ValueError(msg)
        return self


class MeasureExpected(StrEnum):
    """SRP field 13: is a mitigating measure expected shortly."""

    YES = "yes"
    NO = "no"
    ALREADY_EXISTS = "already_exists"


class SuspectedMalicious(StrEnum):
    """SRP field i31: is the incident suspected of malicious acts."""

    YES = "yes"
    NO = "no"
    UNKNOWN = "unknown"


class Details(ContractModel):
    """The narrative fields of the reports, named after the SRP fields."""

    measure_expected_shortly: MeasureExpected | Absent = None
    user_action: NarrativeText | Absent = None
    sensitivity: ShortText | Absent = None
    measures_taken: MeasuresText | Absent = None
    user_measures: NarrativeText | Absent = None
    attack_vector: ShortText | Absent = None
    ar_note: StrictStr | Absent = None
    general_information: NarrativeText | Absent = None
    update_details: MeasuresText | Absent = None
    severity: NarrativeText | Absent = None
    impact: NarrativeText | Absent = None
    malicious_actor: (
        Annotated[StrictStr, Field(max_length=SRP_MALICIOUS_ACTOR_LIMIT)]
        | Absent
    ) = None
    suspected_malicious: SuspectedMalicious | Absent = None
    # No limit: glossary 1.8 states none for this part of i31.
    suspected_malicious_description: StrictStr | Absent = None
    mitigation_measures: NarrativeText | Absent = None
    root_cause: ShortText | Absent = None
    initial_assessment: NarrativeText | Absent = None

    @model_validator(mode="after")
    def _no_description_without_suspicion(self) -> Self:
        """Reject a description of i31 when its answer is ``no``.

        Returns:
            The details, unchanged.

        Raises:
            ValueError: When the SRP form would hide the description.
        """
        if (
            self.suspected_malicious is SuspectedMalicious.NO
            and self.suspected_malicious_description is not None
        ):
            msg = (
                "suspected_malicious_description is not allowed when"
                " suspected_malicious is no"
            )
            raise ValueError(msg)
        return self


class Case(ContractModel):
    """One reporting case, as written in ``case.yaml``."""

    schema_version: SchemaVersion
    id: CaseId
    kind: Kind
    title: ShortText
    summary: NarrativeText | Absent = None
    aware_at: Timestamp
    occurred_at: Timestamp | Absent = None
    source: Source | Absent = None
    manufacturer: Manufacturer | Absent = None
    member_states: Annotated[
        list[MemberState], AfterValidator(_sorted_unique)
    ] = Field(default_factory=list)
    product: Product | Absent = None
    vulnerabilities: Annotated[
        list[VulnerabilityId], AfterValidator(_sorted_unique)
    ] = Field(default_factory=list)
    details: Details = Field(default_factory=Details)

    @field_validator("occurred_at")
    @classmethod
    def _occurred_before_aware(
        cls, value: datetime, info: ValidationInfo
    ) -> datetime:
        """Reject facts dated after the manufacturer became aware of them.

        Args:
            value: When the facts occurred.
            info: The fields validated before it, ``aware_at`` included
                unless it is itself an error.

        Returns:
            ``value``, unchanged.

        Raises:
            ValueError: When ``value`` is after ``aware_at``.
        """
        aware_at = info.data.get("aware_at")
        if aware_at is not None and value > aware_at:
            msg = "must not be after aware_at"
            raise ValueError(msg)
        return value

    @model_validator(mode="after")
    def _fields_match_kind(self) -> Self:
        """Reject the fields that belong to the other kind of case.

        Returns:
            The case, unchanged.

        Raises:
            ValueError: When a field of the other kind has a value.
        """
        incident = self.kind is Kind.INCIDENT
        foreign = (
            VULNERABILITY_ONLY_DETAILS if incident else INCIDENT_ONLY_DETAILS
        )
        given = [
            f"details.{name}"
            for name in foreign
            if getattr(self.details, name) is not None
        ]
        if incident and self.vulnerabilities:
            given.insert(0, "vulnerabilities")
        if given:
            article = "an" if incident else "a"
            msg = (
                f"not allowed on {article} {self.kind} case:"
                f" {', '.join(given)}"
            )
            raise ValueError(msg)
        return self
