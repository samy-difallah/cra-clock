"""The coordinating CSIRT of a Member State, from the bundled table.

The table, ``coordinators.json``, takes the Member States and their
links from ENISA's list of CSIRTs designated as coordinators and the
CSIRT names from the CSIRTs Network member list; both URLs and the
retrieval date are in the file.
"""

from datetime import date
from functools import cache
from importlib.resources import files

from pydantic import BaseModel, ConfigDict

TABLE_FILE = "coordinators.json"


class Csirt(BaseModel):
    """The CSIRT designated as coordinator by one Member State."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    member_state: str
    name: str
    websites: list[str]


class CsirtTable(BaseModel):
    """The bundled table: one coordinator per EU Member State."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    source_url: str
    names_source_url: str
    retrieved_at: date
    csirts: list[Csirt]


@cache
def csirt_table() -> CsirtTable:
    """Read the table bundled in the package, once.

    Returns:
        The table, with its sources and retrieval date.
    """
    text = files(__package__).joinpath(TABLE_FILE).read_text("utf-8")
    return CsirtTable.model_validate_json(text)


def find_csirt(member_state: str) -> Csirt:
    """Look up the coordinating CSIRT of a Member State.

    Args:
        member_state: An ISO 3166-1 alpha-2 code, such as ``GR``.

    Returns:
        The CSIRT of that Member State.

    Raises:
        LookupError: When the table has no entry for ``member_state``.
    """
    for csirt in csirt_table().csirts:
        if csirt.member_state == member_state:
            return csirt
    msg = f"{member_state!r} is not the ISO code of an EU Member State"
    raise LookupError(msg)
