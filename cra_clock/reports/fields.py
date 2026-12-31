"""The SRP field reference: where each field of a report comes from.

The table follows §3 of the design, which follows the SRP glossary of
version ``SRP_GLOSSARY_VERSION``:
https://www.enisa.europa.eu/topics/product-security/single-reporting-platform-srp/cra-srp-glossary2
Not modeled: 4 (set by the SRP from registration), 41 (CSIRT note) and
v28 to v30 (Particularly Exceptional Circumstances, filed on the SRP).
"""

from collections.abc import Callable
from dataclasses import dataclass

from cra_clock.case import CaseFolder, earliest
from cra_clock.models import (
    FixAvailableEvent,
    Kind,
    Report,
    Requirement,
    SuspectedMalicious,
)

Getter = Callable[[CaseFolder], object]
"""Reads the raw value of a field from a loaded case."""

R = Requirement.REQUIRED
O = Requirement.OPTIONAL  # noqa: E741 - the glossary's own letter
A = Requirement.REQUIRED_IF_AVAILABLE
C = Requirement.COPIED
_ = None  # not part of that stage

# SRP IDs whose value is a timestamp, which tables show in local time too.
TIME_FIELDS = frozenset({"v22", "v26", "v26a", "i37", "i38"})
# Names of the fields whose value is a choice of the form, which tables show
# as the form labels it. Names, not SRP IDs: i31 is a choice and a free text.
# The class (9) is not here: "I" and "II" are its labels already.
CHOICE_FIELDS = frozenset(
    {
        "Notification type",
        "Product type",
        "Mitigating measure expected shortly",
        "Suspected of unlawful or malicious acts",
    }
)


@dataclass(frozen=True)
class SrpField:
    """One SRP field: its ID, name, source and requirement per stage.

    ``when`` tells whether the form shows the field for a given case.
    """

    srp_id: str
    name: str
    value: Getter
    stages: tuple[Requirement | None, Requirement | None, Requirement | None]
    when: Callable[[CaseFolder], bool] = lambda _folder: True

    @property
    def kind(self) -> Kind | None:
        """Return the kind of case the field belongs to, ``None`` for both.

        Returns:
            The kind its ID prefix names: ``v`` or ``i``.
        """
        return {"v": Kind.VULNERABILITY, "i": Kind.INCIDENT}.get(
            self.srp_id[0]
        )

    def requirement(self, report: Report) -> Requirement | None:
        """Return how the SRP treats the field in a report.

        Args:
            report: The report drafted.

        Returns:
            The requirement, ``None`` when the field is not part of it.
        """
        return self.stages[list(Report).index(report)]


def _case(path: str) -> Getter:
    """Read a field of ``case.yaml`` by its dotted attribute path.

    Args:
        path: Attribute names from the ``Case`` model, dot-separated.

    Returns:
        A getter giving ``None`` when an object on the path is absent.
    """

    def get(folder: CaseFolder) -> object:
        """Walk the path from the case."""
        value: object = folder.case
        for name in path.split("."):
            value = getattr(value, name, None)
        return value

    return get


def _vulnerability_ids(prefix: str) -> Getter:
    """Read the vulnerability IDs of one scheme, CVE or EUVD.

    Args:
        prefix: ``CVE-`` or ``EUVD-``.

    Returns:
        A getter giving the IDs with that prefix, in case order.
    """
    return lambda folder: [
        v for v in folder.case.vulnerabilities if v.startswith(prefix)
    ]


def _fix_available(folder: CaseFolder) -> object:
    """Read when the fix became available: the earliest unretracted event.

    Args:
        folder: The case.

    Returns:
        The ``at`` of that event, ``None`` when none is recorded.
    """
    fix = earliest(folder.events, lambda e: isinstance(e, FixAvailableEvent))
    return None if fix is None else fix.at


def _suspected(answer: SuspectedMalicious) -> Callable[[CaseFolder], bool]:
    """Tell whether i31 has a given answer.

    Args:
        answer: The answer looked for.

    Returns:
        A condition, true for the cases giving that answer.
    """
    return lambda folder: folder.case.details.suspected_malicious is answer


# In SRP order. Stages: early warning, notification, final report.
SRP_FIELDS = (
    SrpField("1", "Notification type", _case("kind"), (R, _, _)),
    SrpField("2", "Title", _case("title"), (R, _, _)),
    SrpField("3", "Summary", _case("summary"), (R, _, _)),
    SrpField(
        "5",
        "Member States where the product is available",
        _case("member_states"),
        (R, _, _),
    ),
    SrpField("6", "Product name", _case("product.name"), (R, _, _)),
    SrpField("7", "Product version", _case("product.version"), (R, _, _)),
    SrpField(
        "7a",
        "Additional information",
        _case("product.additional_information"),
        (O, _, _),
    ),
    SrpField("8", "Product type", _case("product.type"), (O, _, _)),
    SrpField("9", "Product class", _case("product.product_class"), (O, _, _)),
    SrpField("10", "Product category", _case("product.category"), (O, _, _)),
    SrpField(
        "11",
        "End of support indicator",
        _case("product.end_of_support"),
        (O, _, _),
    ),
    SrpField("12", "Component name", _case("product.components"), (O, _, _)),
    SrpField(
        "13",
        "Mitigating measure expected shortly",
        _case("details.measure_expected_shortly"),
        (O, _, _),
    ),
    SrpField(
        "14",
        "User action able to reduce impact",
        _case("details.user_action"),
        (O, _, _),
    ),
    SrpField(
        "15",
        "Considered sensitivity of information",
        _case("details.sensitivity"),
        (O, O, _),
    ),
    SrpField(
        "16",
        "Corrective or mitigating measures taken",
        _case("details.measures_taken"),
        (O, O, R),
    ),
    SrpField(
        "17",
        "Corrective or mitigating measures users can take",
        _case("details.user_measures"),
        (O, O, R),
    ),
    SrpField("18", "Attack vector", _case("details.attack_vector"), (_, O, _)),
    SrpField("v19", "CVE ID", _vulnerability_ids("CVE-"), (O, _, _)),
    SrpField("v20", "EUVD ID", _vulnerability_ids("EUVD-"), (O, _, _)),
    SrpField(
        "v21",
        "General information",
        _case("details.general_information"),
        (O, R, _),
    ),
    SrpField(
        "v22",
        "Date when the measure became available",
        _fix_available,
        (O, O, R),
    ),
    SrpField(
        "v23",
        "Details about the security update or corrective measure",
        _case("details.update_details"),
        (O, O, R),
    ),
    SrpField(
        "v24",
        "Severity of the vulnerability",
        _case("details.severity"),
        (O, O, R),
    ),
    SrpField(
        "v25",
        "Impact of the vulnerability",
        _case("details.impact"),
        (O, O, R),
    ),
    SrpField(
        "v26",
        "Date and time the manufacturer became aware",
        _case("aware_at"),
        (R, _, _),
    ),
    SrpField(
        "v26a",
        "Date and time the vulnerability was exploited",
        _case("occurred_at"),
        (O, C, _),
    ),
    SrpField(
        "v27",
        "Malicious actor",
        _case("details.malicious_actor"),
        (O, O, A),
    ),
    SrpField(
        "i31",
        "Suspected of unlawful or malicious acts",
        _case("details.suspected_malicious"),
        (R, C, _),
    ),
    # The glossary gives the description of i31 no ID of its own; the form
    # requires it for "Yes", offers it for "Unknown" and hides it for "No".
    SrpField(
        "i31",
        "Description of the suspected acts",
        _case("details.suspected_malicious_description"),
        (R, C, _),
        _suspected(SuspectedMalicious.YES),
    ),
    SrpField(
        "i31",
        "Description of the suspected acts",
        _case("details.suspected_malicious_description"),
        (O, C, _),
        _suspected(SuspectedMalicious.UNKNOWN),
    ),
    SrpField(
        "i32",
        "General information about the nature of the incident",
        _case("details.general_information"),
        (O, R, _),
    ),
    SrpField(
        "i33",
        "Applied and ongoing mitigation measures",
        _case("details.mitigation_measures"),
        (O, O, R),
    ),
    SrpField(
        "i34",
        "Severity of the incident",
        _case("details.severity"),
        (O, O, R),
    ),
    SrpField(
        "i35", "Impact of the incident", _case("details.impact"), (O, O, R)
    ),
    SrpField(
        "i36",
        "Type of threat or root cause",
        _case("details.root_cause"),
        (O, O, R),
    ),
    SrpField(
        "i37",
        "Date and time the manufacturer became aware",
        _case("aware_at"),
        (R, _, _),
    ),
    SrpField(
        "i38",
        "Date and time the incident occurred",
        _case("occurred_at"),
        (O, O, _),
    ),
    SrpField(
        "i39",
        "Initial assessment",
        _case("details.initial_assessment"),
        (O, R, _),
    ),
    SrpField("40", "AR note", _case("details.ar_note"), (O, O, O)),
)
