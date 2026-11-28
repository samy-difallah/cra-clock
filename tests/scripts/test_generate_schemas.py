"""Tests of the JSON Schema generator and its drift check."""

import importlib.util
import json
from pathlib import Path

import pytest

SCRIPT = Path(__file__).parents[2] / "scripts" / "generate_schemas.py"
_spec = importlib.util.spec_from_file_location("generate_schemas", SCRIPT)
generate_schemas = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(generate_schemas)

NAMES = [
    "case.schema.json",
    "event.schema.json",
    "report-draft.schema.json",
    "status.schema.json",
]


def test_committed_schemas_match_the_models():
    """The schemas in ``schemas/`` are those the models generate."""
    generate_schemas.main(["--check"])


def test_writes_one_schema_per_document(tmp_path):
    """Each document of the contract gets its schema file."""
    generate_schemas.main([], schemas_dir=tmp_path)
    assert sorted(path.name for path in tmp_path.iterdir()) == NAMES


def test_schemas_have_no_null(tmp_path):
    """Absent fields are optional, never null, in every schema."""
    generate_schemas.main([], schemas_dir=tmp_path)
    for name in NAMES:
        text = (tmp_path / name).read_text(encoding="utf-8")
        assert "null" not in text, name
        json.loads(text)


def test_check_fails_on_an_edited_schema(tmp_path):
    """A hand edit, or a model change without regenerating, is caught."""
    generate_schemas.main([], schemas_dir=tmp_path)
    generate_schemas.main(["--check"], schemas_dir=tmp_path)
    (tmp_path / "status.schema.json").write_text("{}\n", encoding="utf-8")
    with pytest.raises(SystemExit, match=r"status\.schema\.json"):
        generate_schemas.main(["--check"], schemas_dir=tmp_path)


def test_check_fails_on_a_missing_schema(tmp_path):
    """A schema that was never generated is caught too."""
    with pytest.raises(SystemExit, match=r"case\.schema\.json"):
        generate_schemas.main(["--check"], schemas_dir=tmp_path)


@pytest.mark.parametrize(
    ("name", "field"),
    [
        ("case.schema.json", "aware_at"),
        ("event.schema.json", "oneOf"),
        ("report-draft.schema.json", "missing"),
        ("status.schema.json", "cases"),
    ],
)
def test_schemas_describe_their_fields(name, field):
    """Each schema spells out its document, not just ``any`` object."""
    schema = json.loads(generate_schemas.render()[name])
    assert field in schema.get("properties", schema)
