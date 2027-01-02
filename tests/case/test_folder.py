"""Tests of opening and loading case folders."""

import errno
import os
import shutil
from datetime import datetime, timedelta
from pathlib import Path

import pytest
import yaml

from cra_clock.case import (
    CASE_FILE,
    EVENTS_FILE,
    CaseError,
    load_case,
    open_case,
)
from cra_clock.models import Kind

FIXTURES = Path(__file__).parent / "fixtures"


def _open(root, now, aware_at="2026-11-23T14:05:00+01:00", **kwargs):
    """Open a vulnerability case with a default title."""
    return open_case(
        root,
        kwargs.pop("kind", Kind.VULNERABILITY),
        kwargs.pop("title", "A title"),
        datetime.fromisoformat(aware_at),
        now,
        **kwargs,
    )


def _problems(error):
    """Return each problem as ``(file name, line, field, message)``."""
    return [
        (p.file.name if p.file else None, p.line, p.field, p.message)
        for p in error.value.problems
    ]


def test_open_case_writes_the_case_file_and_the_opened_event(
    vulnerability, root
):
    """The folder holds both files; the timeline starts with opened."""
    assert vulnerability.path == root / "2026-0001"
    assert vulnerability.case.aware_at.isoformat() == (
        "2026-11-23T13:05:00+00:00"
    )
    assert vulnerability.case.vulnerabilities == ["CVE-2026-1234"]
    assert (vulnerability.path / EVENTS_FILE).read_text() == (
        '{"seq":1,"type":"opened","at":"2026-11-23T14:00:00Z",'
        '"recorded_at":"2026-11-23T14:00:00Z"}\n'
    )


@pytest.mark.parametrize("fixture", ["vulnerability", "incident"])
def test_an_opened_case_loads_back_unchanged(fixture, request):
    """The template reads back as the case and events open returned."""
    folder = request.getfixturevalue(fixture)
    assert load_case(folder.path) == folder


def test_the_template_hints_the_details_of_its_kind_only(
    vulnerability, incident
):
    """Each kind's template hints its own details, commented out."""
    vulnerable = (vulnerability.path / CASE_FILE).read_text()
    intrusion = (incident.path / CASE_FILE).read_text()
    assert '#   update_details: ""' in vulnerable
    assert (
        '#   measure_expected_shortly: ""  # "yes", "no", "already_exists"\n'
    ) in vulnerable
    assert (
        '#   suspected_malicious: ""  # "yes", "no", "unknown"\n'
    ) in intrusion
    assert "initial_assessment" not in vulnerable
    assert '#   initial_assessment: ""' in intrusion
    assert "update_details" not in intrusion
    assert "vulnerabilities" not in intrusion


def test_a_case_without_vulnerabilities_hints_them(root, now):
    """A vulnerability case opened without IDs gets a commented hint."""
    folder = _open(root, now)
    assert "# vulnerabilities: []" in (folder.path / CASE_FILE).read_text()


def test_the_given_values_are_quoted_safely(root, now):
    """A title with YAML syntax in it reads back as written."""
    title = "RCE: in 'update' # not a comment"
    folder = _open(root, now, title=title)
    assert load_case(folder.path).case.title == title


def test_case_ids_follow_on_within_their_year(root, now):
    """The next ID follows the highest of the year, other years aside."""
    root.mkdir()
    (root / "2026-0007").mkdir()
    (root / "2025-0012").mkdir()
    (root / "notes.txt").write_text("")
    assert _open(root, now).path.name == "2026-0008"
    assert _open(root, now).path.name == "2026-0009"
    assert _open(root, now, "2025-06-01T00:00:00Z").path.name == "2025-0013"


@pytest.mark.parametrize(
    ("aware_at", "case_id"),
    [
        ("2027-01-01T00:30:00+01:00", "2026-0001"),
        ("2026-12-31T23:30:00-01:00", "2027-0001"),
    ],
)
def test_the_case_id_takes_the_utc_year(root, now, aware_at, case_id):
    """Around New Year, the year is the one of ``aware_at`` in UTC."""
    later = now + timedelta(days=60)
    assert _open(root, later, aware_at).path.name == case_id


@pytest.mark.parametrize("aware_at", ["13:59:59", "14:00:00"])
def test_a_case_may_open_as_soon_as_you_are_aware(root, now, aware_at):
    """Awareness a second before the opening, or at the same time."""
    folder = _open(root, now, f"2026-11-23T{aware_at}Z")
    assert load_case(folder.path) == folder


def test_a_future_awareness_is_refused(root, now):
    """A second too late already delays the deadlines; nothing is written."""
    with pytest.raises(CaseError) as error:
        _open(root, now, "2026-11-23T15:00:01+01:00")
    assert _problems(error) == [
        (None, None, "aware_at", "2026-11-23T14:00:01Z is in the future")
    ]
    assert not root.exists()


def test_a_year_without_free_ids_is_an_error(root, now):
    """After 9999 cases in a year, open refuses rather than overflow."""
    root.mkdir()
    (root / "2026-9999").mkdir()
    with pytest.raises(CaseError, match="every case ID of 2026 is taken"):
        _open(root, now)


@pytest.mark.parametrize(
    ("kwargs", "field"),
    [
        ({"title": "x" * 256}, "title"),
        ({"kind": Kind.INCIDENT, "vulnerabilities": ["CVE-2026-1"]}, None),
        ({"vulnerabilities": ["GHSA-1234"]}, "vulnerabilities.0"),
        ({"aware_at": "2026-11-23T14:05:00"}, "aware_at"),
        ({"aware_at": "0026-11-23T14:05:00Z"}, "aware_at"),
    ],
)
def test_invalid_values_write_nothing(root, now, kwargs, field):
    """Values that break the contract are reported; no folder is made."""
    with pytest.raises(CaseError) as error:
        _open(root, now, **kwargs)
    assert [p.field for p in error.value.problems] == [field]
    assert not root.exists()


@pytest.mark.parametrize("failing", [CASE_FILE, EVENTS_FILE])
@pytest.mark.parametrize(
    "error", [OSError(errno.ENOSPC, "disk full"), KeyboardInterrupt()]
)
def test_an_open_that_fails_midway_leaves_no_folder(
    root, now, monkeypatch, failing, error
):
    """Whichever file fails, other cases stay and the ID is free again."""
    kept = _open(root, now)
    synced = []

    def fsync(fd):
        """Fail on the file chosen, the case file being synced first."""
        synced.append(fd)
        if len(synced) == [CASE_FILE, EVENTS_FILE].index(failing) + 1:
            raise error

    with monkeypatch.context() as patch:
        patch.setattr(os, "fsync", fsync)
        with pytest.raises(type(error)) as caught:
            _open(root, now)
    if isinstance(error, OSError):
        assert caught.value.filename == str(root / "2026-0002" / failing)
    assert list(root.iterdir()) == [kept.path]
    assert load_case(kept.path) == kept
    assert _open(root, now).path.name == "2026-0002"


def test_load_case_reports_every_problem_with_file_line_and_field():
    """All problems of both files come at once, in line order."""
    with pytest.raises(CaseError) as error:
        load_case(FIXTURES / "2026-0001")
    assert _problems(error) == [
        ("case.yaml", 7, "colour", "Extra inputs are not permitted"),
        ("case.yaml", 8, "product.version", "Field required"),
        (
            "case.yaml",
            12,
            "member_states.1",
            "'XX' is not the ISO code of an EU Member State",
        ),
        ("case.yaml", 13, "title", "duplicate key"),
        ("events.jsonl", 2, "seq", "must be the line number, 2"),
        (
            "events.jsonl",
            3,
            "report",
            "Input should be 'early_warning', 'notification' or "
            "'final_report'",
        ),
        (
            "events.jsonl",
            4,
            None,
            "invalid JSON: Unterminated string starting at",
        ),
        ("events.jsonl", 4, None, "the last line must end with a newline"),
    ]


def test_a_folder_named_after_another_case_is_an_error(vulnerability):
    """The folder name and the ``id`` field must agree."""
    moved = vulnerability.path.with_name("2026-0002")
    shutil.copytree(vulnerability.path, moved)
    with pytest.raises(CaseError) as error:
        load_case(moved)
    assert _problems(error) == [
        ("case.yaml", 4, "id", "must match the folder name '2026-0002'")
    ]


@pytest.mark.parametrize(
    ("text", "problem"),
    [
        ("", (None, None, "Input should be a valid dictionary")),
        ("[1, 2]", (1, None, "Input should be a valid dictionary")),
        ("title: [unclosed\n", (2, None, "invalid YAML")),
        ("id: a\n---\nid: b\n", (2, None, "invalid YAML")),
        ("loop: &a [*a]\n", (1, "loop", "Extra inputs are not permitted")),
    ],
)
def test_a_broken_case_file_is_reported(vulnerability, text, problem):
    """Empty, non-mapping, unparsable or cyclic files are problems."""
    (vulnerability.path / CASE_FILE).write_text(text)
    with pytest.raises(CaseError) as error:
        load_case(vulnerability.path)
    assert any(
        (name, line, field) == ("case.yaml", *problem[:2])
        and message.startswith(problem[2])
        for name, line, field, message in _problems(error)
    )


MEASURE = "Input should be 'yes', 'no' or 'already_exists'"


@pytest.mark.parametrize(
    ("text", "field", "message"),
    [
        (
            "details: {measure_expected_shortly: no}",
            "details.measure_expected_shortly",
            f'{MEASURE}; write "no", with the quotes',
        ),
        (
            "details: {measure_expected_shortly: Yes}",
            "details.measure_expected_shortly",
            f'{MEASURE}; write "yes", with the quotes',
        ),
        (
            "details: {measure_expected_shortly: true}",
            "details.measure_expected_shortly",
            MEASURE,
        ),
        (
            "details: {measure_expected_shortly: 'No'}",
            "details.measure_expected_shortly",
            MEASURE,
        ),
        (
            "product: {name: p, version: 1.0}",
            "product.version",
            'Input should be a valid string; write "1.0", with the quotes',
        ),
        (
            "summary: [no]",
            "summary",
            "Input should be a valid string",
        ),
        (
            "product: {name: p, version: v, end_of_support: 'no'}",
            "product.end_of_support",
            "Input should be a valid boolean;"
            " write true or false, without quotes",
        ),
    ],
)
def test_a_quoting_mistake_says_what_to_write(
    vulnerability, text, field, message
):
    """YAML turns an unquoted no or 1.0 into something else than text."""
    file = vulnerability.path / CASE_FILE
    given = file.read_text()
    file.write_text(f"{given}{text}\n")
    with pytest.raises(CaseError) as error:
        load_case(vulnerability.path)
    line = len(given.splitlines()) + 1
    assert _problems(error) == [("case.yaml", line, field, message)]


@pytest.mark.parametrize(
    ("text", "field", "message"),
    [
        ("occurred_at: 2026-11-31T10:00:00Z", "occurred_at", "day "),
        ("occurred_at: 2026-13-01T10:00:00Z", "occurred_at", "month "),
        ("occurred_at: 2026-11-30T25:00:00Z", "occurred_at", "hour "),
        ("occurred_at: 2026-11-30T10:00:00+99:00", "occurred_at", "offset "),
        ("2026-11-31: x", "2026-11-31", "day "),
        ("member_states: [FR, 2026-11-31]", "member_states.1", "day "),
        (
            "product: {name: p, version: 0x_}",
            "product.version",
            'not a number; write "0x_", with the quotes',
        ),
        ("summary: !!int ''", "summary", "not a number"),
        ("summary: !!bool x", "summary", "not a boolean"),
        ("summary: !!timestamp x", "summary", "not a timestamp"),
    ],
)
def test_a_value_yaml_cannot_convert_is_reported(
    vulnerability, text, field, message
):
    """An impossible date or number is a problem, not a crash."""
    file = vulnerability.path / CASE_FILE
    given = file.read_text()
    file.write_text(f"{given}{text}\n")
    with pytest.raises(CaseError) as error:
        load_case(vulnerability.path)
    [problem] = _problems(error)
    line = len(given.splitlines()) + 1
    assert problem[:3] == ("case.yaml", line, field)
    assert problem[3].startswith(message)


def test_an_occurrence_after_aware_at_is_reported_on_its_line(vulnerability):
    """Neither ``validate`` nor ``draft`` accepts the case."""
    file = vulnerability.path / CASE_FILE
    given = file.read_text()
    file.write_text(f"{given}occurred_at: 9000-01-01T00:00:00Z\n")
    with pytest.raises(CaseError) as error:
        load_case(vulnerability.path)
    line = len(given.splitlines()) + 1
    message = "must not be after aware_at"
    assert _problems(error) == [("case.yaml", line, "occurred_at", message)]


def test_every_value_yaml_cannot_convert_is_reported_at_once(vulnerability):
    """With duplicate keys; a key that is a list does not get in the way."""
    (vulnerability.path / CASE_FILE).write_text(
        "occurred_at: 2026-11-31T10:00:00Z\n"
        "title: a\n"
        "title: b\n"
        "summary: 0x_\n"
        "? [a]\n"
        ": b\n"
    )
    with pytest.raises(CaseError) as error:
        load_case(vulnerability.path)
    assert [(line, field) for _, line, field, _ in _problems(error)] == [
        (1, "occurred_at"),
        (3, "title"),
        (4, "summary"),
    ]


def test_a_case_file_that_is_not_utf8_is_reported(vulnerability):
    """Bytes that are not UTF-8 are a problem, not a crash."""
    (vulnerability.path / CASE_FILE).write_bytes(b"title: \xff\n")
    with pytest.raises(CaseError, match="not UTF-8 text"):
        load_case(vulnerability.path)


def test_missing_files_are_reported(tmp_path):
    """A folder without its files reports both."""
    folder = tmp_path / "2026-0001"
    folder.mkdir()
    with pytest.raises(CaseError) as error:
        load_case(folder)
    assert [(p.file.name, p.message) for p in error.value.problems] == [
        ("case.yaml", "cannot read: No such file or directory"),
        ("events.jsonl", "cannot read: No such file or directory"),
    ]


@pytest.mark.parametrize(
    ("content", "line", "message"),
    [
        (b"", None, "the first event must be opened"),
        (b"\xff\n", None, "not UTF-8 text"),
        (b"\n", 1, "invalid JSON: Expecting value"),
    ],
)
def test_a_broken_events_file_is_reported(
    vulnerability, content, line, message
):
    """An empty, non-UTF-8 or blank-line timeline is a problem."""
    (vulnerability.path / EVENTS_FILE).write_bytes(content)
    with pytest.raises(CaseError) as error:
        load_case(vulnerability.path)
    assert _problems(error) == [("events.jsonl", line, None, message)]


def test_a_last_event_without_its_newline_is_reported(vulnerability):
    """An event that parses is still a problem when its line is cut."""
    file = vulnerability.path / EVENTS_FILE
    file.write_text(file.read_text().removesuffix("\n"))
    with pytest.raises(CaseError) as error:
        load_case(vulnerability.path)
    assert _problems(error) == [
        ("events.jsonl", 1, None, "the last line must end with a newline")
    ]


def test_events_are_checked_even_when_the_case_file_is_broken(
    vulnerability,
):
    """A broken case file does not hide the problems of the timeline."""
    case_file = vulnerability.path / CASE_FILE
    data = yaml.safe_load(case_file.read_text())
    del data["title"]
    case_file.write_text(yaml.safe_dump(data))
    with (vulnerability.path / EVENTS_FILE).open("a") as events:
        events.write("{}\n")
    with pytest.raises(CaseError) as error:
        load_case(vulnerability.path)
    assert [p.file.name for p in error.value.problems] == [
        "case.yaml",
        "events.jsonl",
    ]
