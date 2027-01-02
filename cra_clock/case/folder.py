"""Case folders: ``case.yaml`` written by people, ``events.jsonl`` by us."""

import json
import re
import shutil
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

import yaml
from pydantic import ValidationError

from cra_clock.case.events import (
    check_event,
    check_filing_date,
    repeated_fact,
)
from cra_clock.case.files import append_line, write_atomic
from cra_clock.case.problems import (
    CaseError,
    FieldPath,
    Problem,
    dotted,
    rfc3339,
    validation_errors,
)
from cra_clock.models import (
    EVENT_ADAPTER,
    INCIDENT_ONLY_DETAILS,
    SCHEMA_VERSION,
    VULNERABILITY_ONLY_DETAILS,
    Case,
    Details,
    EstablishmentBasis,
    Event,
    EventType,
    Kind,
    MeasureExpected,
    ProductClass,
    ProductType,
    SourceType,
    SuspectedMalicious,
    is_empty,
)

CASE_FILE = "case.yaml"
EVENTS_FILE = "events.jsonl"
CASE_SEQ_DIGITS = 4
MAX_CASE_SEQ = 10**CASE_SEQ_DIGITS - 1
# Lets open_case validate its input before an ID is claimed.
_PLACEHOLDER_ID = "0000-0000"
_YAML_STRING = "tag:yaml.org,2002:str"
_YAML_TIMESTAMP = "tag:yaml.org,2002:timestamp"
# The unquoted values YAML converts, and what a person calls them.
_YAML_CONVERTED = {
    "tag:yaml.org,2002:bool": "boolean",
    "tag:yaml.org,2002:float": "number",
    "tag:yaml.org,2002:int": "number",
    _YAML_TIMESTAMP: "timestamp",
}
# What PyYAML lets through, instead of a YAMLError, when one of these
# conversions fails.
_CONVERSION_ERRORS = (ArithmeticError, AttributeError, LookupError, ValueError)
# The choices YAML reads as booleans when they are not quoted.
_QUOTED_CHOICES = {
    "measure_expected_shortly": MeasureExpected,
    "suspected_malicious": SuspectedMalicious,
}
_DESIGN_URL = (
    "https://github.com/samy-difallah/cra-clock/blob/main/docs/design.md"
)


@dataclass
class CaseFolder:
    """A loaded case: its folder, its case file and its timeline."""

    path: Path
    case: Case
    events: list[Event]


def load_case(path: Path) -> CaseFolder:
    """Read and check a case folder against the data contract.

    Args:
        path: The case folder, named after the case ID.

    Returns:
        The case and its events.

    Raises:
        CaseError: With every problem found in the folder, each with
            its file, line and field when known.
    """
    # shortcut: no lock against writers, so a read during open or record
    # may report missing files or a half-written last line that a rerun
    # does not; lock the folder (v0.2 hash chain) if scheduled reads do.
    problems: list[Problem] = []
    case = _read_case_file(path, problems)
    events = _read_events(
        path / EVENTS_FILE, None if case is None else case.kind, problems
    )
    if problems or case is None:
        raise CaseError(problems)
    return CaseFolder(path, case, events)


def open_case(
    root: Path,
    kind: Kind,
    title: str,
    aware_at: datetime,
    now: datetime,
    vulnerabilities: Iterable[str] = (),
) -> CaseFolder:
    """Create a case folder with its case file and ``opened`` event.

    The case ID is ``<year>-<seq>``: the UTC year of ``aware_at`` and the
    next free four-digit number of that year under ``root``.

    Args:
        root: The folder holding every case; created when missing.
        kind: What the case reports.
        title: SRP field 2.
        aware_at: When the manufacturer became aware.
        now: The time of the ``opened`` event.
        vulnerabilities: CVE and EUVD IDs, for a vulnerability case.

    Returns:
        The new case and its ``opened`` event.

    Raises:
        CaseError: When the values break the contract or ``aware_at`` is
            after ``now`` (nothing is then written), or when the year has
            no free case ID left.
        OSError: When the folder or a file cannot be written; no case
            folder is then left.
    """
    data: dict[str, object] = {
        "schema_version": SCHEMA_VERSION,
        "id": _PLACEHOLDER_ID,
        "kind": kind,
        "title": title,
        "aware_at": aware_at,
    }
    if vulnerabilities := list(vulnerabilities):
        data["vulnerabilities"] = vulnerabilities
    opened = EVENT_ADAPTER.validate_python(
        {"seq": 1, "type": EventType.OPENED, "at": now, "recorded_at": now}
    )
    try:
        aware = Case.model_validate(data).aware_at
    except ValidationError as error:
        raise CaseError(
            [
                Problem(None, message, field=dotted(location))
                for location, message, _ in validation_errors(error, data)
            ]
        ) from error
    if aware > opened.at:
        # A later start would delay every deadline that depends on it.
        msg = f"{rfc3339(aware)} is in the future"
        raise CaseError([Problem(None, msg, field="aware_at")])
    path = _claim_case_folder(root, aware.year)
    try:
        case = Case.model_validate(data | {"id": path.name})
        write_atomic(path / CASE_FILE, _case_template(case))
        append_line(
            path / EVENTS_FILE, EVENT_ADAPTER.dump_json(opened).decode()
        )
    except BaseException:
        # Half a case is an error in every later status; the ID was never
        # given out. A failed cleanup must not hide the first error.
        shutil.rmtree(path, ignore_errors=True)
        raise
    return CaseFolder(path, case, [opened])


def record_event(
    folder: CaseFolder, event: Mapping[str, object], now: datetime
) -> Event:
    """Append one event to the timeline of a case.

    Args:
        folder: The case, as loaded by ``load_case``; its ``events`` gets
            the new event.
        event: The fields of the event, without ``seq`` and
            ``recorded_at``, which are set here.
        now: The ``recorded_at`` of the new line.

    Returns:
        The event written.

    Raises:
        CaseError: When the event breaks the contract or the rules of
            the timeline; nothing is then written.
        OSError: When the timeline cannot be written.
    """
    # shortcut: assumes one writer per case between load_case and this
    # append; re-read the timeline first if concurrent recording appears.
    seq = len(folder.events) + 1
    reserved = sorted({"seq", "recorded_at"} & event.keys())
    if reserved:
        raise CaseError(
            [Problem(None, "set by cra-clock", field=key) for key in reserved]
        )
    # Here and not in the model, which also reads the older timelines.
    given = {k: v for k, v in event.items() if not is_empty(v)}
    data = {**given, "seq": seq, "recorded_at": now}
    try:
        new = EVENT_ADAPTER.validate_python(data)
    except ValidationError as error:
        raise CaseError(
            [
                Problem(None, message, field=dotted(location))
                for location, message, _ in validation_errors(error, data)
            ]
        ) from error
    report = getattr(new, "report", None)
    if repeated := repeated_fact(folder.events, new.type, report):
        fact = (
            f"{report} is already filed"
            if report
            else f"{new.type} is already recorded"
        )
        raise CaseError([Problem(None, f"{fact}, as event {repeated.seq}")])
    if message := check_event(
        folder.case.kind, folder.events, new
    ) or check_filing_date(folder.case.aware_at, folder.events, new):
        raise CaseError([Problem(None, message)])
    append_line(
        folder.path / EVENTS_FILE, EVENT_ADAPTER.dump_json(new).decode()
    )
    folder.events.append(new)
    return new


def _claim_case_folder(root: Path, year: int) -> Path:
    """Create the folder of the next free case ID of a year.

    ``mkdir`` fails when the folder exists, so two ``open`` running at
    once never share an ID.

    Args:
        root: The folder holding every case.
        year: The UTC year of ``aware_at``.

    Returns:
        The new, empty case folder.

    Raises:
        CaseError: When every ID of the year is taken.
    """
    root.mkdir(parents=True, exist_ok=True)
    pattern = re.compile(rf"{year}-(\d{{{CASE_SEQ_DIGITS}}})")
    while True:
        taken = [
            int(match.group(1))
            for entry in root.iterdir()
            if (match := pattern.fullmatch(entry.name))
        ]
        seq = max(taken, default=0) + 1
        if seq > MAX_CASE_SEQ:
            msg = f"every case ID of {year} is taken"
            raise CaseError([Problem(root, msg)])
        path = root / f"{year}-{seq:0{CASE_SEQ_DIGITS}d}"
        try:
            path.mkdir()
        except FileExistsError:
            continue
        return path


def _case_template(case: Case) -> str:
    """Write the case file of a new case, with every other field hinted.

    Args:
        case: The case as ``open_case`` validated it.

    Returns:
        The text of ``case.yaml``.
    """
    given = yaml.safe_dump(
        case.model_dump(mode="json", exclude_unset=True),
        allow_unicode=True,
        sort_keys=False,
    )
    foreign = (
        VULNERABILITY_ONLY_DETAILS
        if case.kind is Kind.INCIDENT
        else INCIDENT_ONLY_DETAILS
    )
    choices = {
        name: "  # " + ", ".join(f'"{choice}"' for choice in enum)
        for name, enum in _QUOTED_CHOICES.items()
    }
    details = "".join(
        f'#   {name}: ""{choices.get(name, "")}\n'
        for name in Details.model_fields
        if name not in foreign
    )
    vulnerabilities = (
        "# vulnerabilities: []  # CVE and EUVD IDs\n"
        if case.kind is Kind.VULNERABILITY and not case.vulnerabilities
        else ""
    )
    return (
        f"# cra-clock case {case.id}: written by people, never rewritten"
        " by cra-clock.\n"
        f"# Field reference: {_DESIGN_URL}#3-data-contract\n"
        f"{given}"
        "\n"
        "# Every other field is optional: uncomment it and fill it in as\n"
        '# the case progresses. An empty value means "not provided yet".\n'
        '# summary: ""\n'
        '# occurred_at: ""  # RFC 3339 with an offset\n'
        "# source:\n"
        f"#   type: {SourceType.MANUAL}  # {', '.join(SourceType)}\n"
        '#   reference: ""\n'
        "# manufacturer:\n"
        '#   name: ""\n'
        "#   establishment:  # Article 14(7): the coordinating CSIRT\n"
        f"#     basis: {EstablishmentBasis.MAIN_ESTABLISHMENT}"
        f"  # {', '.join(EstablishmentBasis)}\n"
        '#     member_state: ""  # ISO 3166-1 alpha-2: FR, DE, GR...\n'
        "# member_states: []  # where the product is made available\n"
        f"{vulnerabilities}"
        "# product:\n"
        '#   name: ""\n'
        '#   version: ""\n'
        '#   additional_information: ""  # on the manufacturer, not the'
        " product\n"
        f"#   type: {ProductType.DEFAULT}  # {', '.join(ProductType)}\n"
        f"#   class: {ProductClass.CLASS_I}"
        f"  # {', '.join(ProductClass)}, important products only\n"
        '#   category: ""\n'
        "#   end_of_support: false\n"
        "#   components: []\n"
        "# details:\n"
        f"{details}"
    )


def _read_case_file(path: Path, problems: list[Problem]) -> Case | None:
    """Read ``case.yaml`` with the safe loader and validate it.

    Args:
        path: The case folder.
        problems: Where the problems found are added.

    Returns:
        The case, or ``None`` when it could not be validated.
    """
    file = path / CASE_FILE
    try:
        text = file.read_text(encoding="utf-8")
        # compose builds nodes only, for their line numbers.
        node = yaml.compose(text, Loader=yaml.SafeLoader)
        data = yaml.safe_load(text)
    except OSError as error:
        problems.append(Problem(file, f"cannot read: {error.strerror}"))
        return None
    except UnicodeDecodeError:
        problems.append(Problem(file, "not UTF-8 text"))
        return None
    except yaml.YAMLError as error:
        mark = getattr(error, "problem_mark", None)
        line = None if mark is None else mark.line + 1
        reason = getattr(error, "problem", None) or str(error)
        problems.append(Problem(file, f"invalid YAML: {reason}", line))
        return None
    except _CONVERSION_ERRORS:
        # An impossible date, such as 31 November: _node_problems finds it.
        problems.extend(_node_problems(file, node))
        return None
    found = _node_problems(file, node)
    try:
        case = Case.model_validate(data)
    except ValidationError as error:
        found.extend(
            Problem(
                file,
                message + _quoting_hint(node, location, message, error_type),
                _locate(node, location)[0],
                dotted(location),
            )
            for location, message, error_type in validation_errors(error, data)
        )
        case = None
    problems.extend(sorted(found, key=lambda problem: problem.line or 0))
    if case is None:
        return None
    if case.id != path.name:
        problems.append(
            Problem(
                file,
                f"must match the folder name {path.name!r}",
                _locate(node, ("id",))[0],
                "id",
            )
        )
    return case


def _quoting_hint(
    root: yaml.Node | None, path: FieldPath, message: str, error_type: str
) -> str:
    """Tell when quotes are what is wrong with a value.

    YAML reads an unquoted ``no`` as false and ``1.0`` as a number, so
    the message alone asks for what the person believes they wrote.

    Args:
        root: The document's root node.
        path: The field path.
        message: The message of the error.
        error_type: Its Pydantic type.

    Returns:
        What to write instead, to add to the message, or nothing.
    """
    if error_type == "bool_type":
        return "; write true or false, without quotes"
    node = _locate(root, path)[1]
    if not isinstance(node, yaml.ScalarNode) or node.tag == _YAML_STRING:
        return ""
    if error_type == "string_type":
        return f'; write "{node.value}", with the quotes'
    # YAML also reads No and NO as false; the choices are in lowercase.
    choice = node.value.lower()
    if error_type == "enum" and f"'{choice}'" in message:
        return f'; write "{choice}", with the quotes'
    return ""


def _locate(
    node: yaml.Node | None, path: FieldPath
) -> tuple[int | None, yaml.Node | None]:
    """Find the line and the value of a field in the YAML nodes.

    Args:
        node: The document's root node, ``None`` for an empty file.
        path: The field path; a missing field points at its parent.

    Returns:
        The line number, from 1, of the deepest key or item found, and
        the node of its value.
    """
    if node is None:
        return None, None
    line = node.start_mark.line
    for segment in path:
        if isinstance(node, yaml.MappingNode):
            pair = next(
                ((k, v) for k, v in node.value if k.value == segment), None
            )
            if pair is None:
                break
            line, node = pair[0].start_mark.line, pair[1]
        elif (
            isinstance(node, yaml.SequenceNode)
            and isinstance(segment, int)
            and 0 <= segment < len(node.value)
        ):
            node = node.value[segment]
            line = node.start_mark.line
        else:
            break
    return line + 1, node


def _node_problems(file: Path, root: yaml.Node | None) -> list[Problem]:
    """Find what the YAML loader does not report, with its line and field.

    It silently overwrites duplicate keys, and stops without a line on a
    value it cannot convert.

    Args:
        file: The case file, for the problems.
        root: The document's root node.

    Returns:
        One problem per repeated key or value impossible to convert, in
        line order.
    """
    found: list[Problem] = []
    # An alias may make the node graph cyclic: visit each node once.
    seen: set[int] = set()
    stack: list[tuple[yaml.Node | None, FieldPath]] = [(root, ())]
    while stack:
        node, path = stack.pop()
        if node is None or id(node) in seen:
            continue
        seen.add(id(node))
        if isinstance(node, yaml.MappingNode):
            keys: set[object] = set()
            for key, value in node.value:
                if not isinstance(key, yaml.ScalarNode):
                    # An error of the loader, unless a value stopped it first.
                    continue
                here = (*path, key.value)
                if key.value in keys:
                    found.append(
                        Problem(
                            file,
                            "duplicate key",
                            key.start_mark.line + 1,
                            dotted(here),
                        )
                    )
                keys.add(key.value)
                stack.extend([(key, here), (value, here)])
        elif isinstance(node, yaml.SequenceNode):
            stack.extend(
                (item, (*path, index)) for index, item in enumerate(node.value)
            )
        elif message := _conversion_error(node):
            line = node.start_mark.line + 1
            found.append(Problem(file, message, line, dotted(path)))
    return sorted(found, key=lambda problem: problem.line or 0)


def _conversion_error(node: yaml.Node) -> str | None:
    """Tell why YAML cannot convert a value, such as 31 November.

    Args:
        node: The node of the value.

    Returns:
        What is wrong with it, or ``None`` when YAML can read it.
    """
    if node.tag not in _YAML_CONVERTED:
        return None
    try:
        yaml.SafeLoader("").construct_object(node)
    except _CONVERSION_ERRORS as error:
        if node.tag == _YAML_TIMESTAMP and isinstance(error, ValueError):
            return str(error)
        kind = _YAML_CONVERTED[node.tag]
        return f'not a {kind}; write "{node.value}", with the quotes'
    return None


def _read_events(
    file: Path, kind: Kind | None, problems: list[Problem]
) -> list[Event]:
    """Read ``events.jsonl`` and replay the rules of the timeline.

    Args:
        file: The events file.
        kind: The kind of the case, ``None`` when unknown.
        problems: Where the problems found are added.

    Returns:
        The events that could be read, in file order.
    """
    try:
        text = file.read_text(encoding="utf-8")
    except OSError as error:
        problems.append(Problem(file, f"cannot read: {error.strerror}"))
        return []
    except UnicodeDecodeError:
        problems.append(Problem(file, "not UTF-8 text"))
        return []
    # split, not splitlines: U+2028 inside a JSON string is no line break.
    lines = text.split("\n")
    if lines[-1] == "":
        lines.pop()
    if not lines:
        problems.append(Problem(file, "the first event must be opened"))
    events: list[Event] = []
    for number, line in enumerate(lines, start=1):
        try:
            data = json.loads(line)
        except json.JSONDecodeError as error:
            problems.append(
                Problem(file, f"invalid JSON: {error.msg}", number)
            )
            continue
        try:
            event = EVENT_ADAPTER.validate_python(data)
        except ValidationError as error:
            problems.extend(
                Problem(file, message, number, dotted(location))
                for location, message, _ in validation_errors(error, data)
            )
            continue
        if event.seq != number:
            problems.append(
                Problem(
                    file, f"must be the line number, {number}", number, "seq"
                )
            )
        elif message := check_event(kind, events, event):
            problems.append(Problem(file, message, number))
        events.append(event)
    if text and not text.endswith("\n"):
        # The next append would be glued onto this line.
        msg = "the last line must end with a newline"
        problems.append(Problem(file, msg, len(lines)))
    return events
