"""Tests of the ``validate`` command."""

from cra_clock.case import CASE_FILE
from cra_clock.cli import EXIT_PROBLEMS


def test_valid_cases_print_nothing_and_exit_0(invoke, case_id):
    """Only the summary, on stderr, when every case is valid."""
    (invoke.root / ".git").mkdir()
    result = invoke("validate")
    assert result.exit_code == 0
    assert result.stdout == ""
    assert result.stderr == "1 case(s) checked, 0 with problems\n"


def test_problems_are_printed_with_file_line_and_field(invoke, case_id):
    """Each problem is one line on stdout; the exit code is 1."""
    case_file = invoke.root / case_id / CASE_FILE
    case_file.write_text(case_file.read_text() + "colour: red\n")
    lines = case_file.read_text().count("\n")
    result = invoke("validate", case_id)
    assert result.exit_code == EXIT_PROBLEMS
    assert result.stdout == (
        f"{case_file}:{lines}: colour: Extra inputs are not permitted\n"
    )
    assert result.stderr == "1 case(s) checked, 1 with problems\n"


def test_a_missing_root_has_no_case(invoke):
    """Before the first ``open``, there is nothing to check."""
    result = invoke("validate")
    assert result.exit_code == 0
    assert result.stderr == "0 case(s) checked, 0 with problems\n"
