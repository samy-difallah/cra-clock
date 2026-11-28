"""Generate the JSON Schemas of the data contract into ``schemas/``.

Run ``python scripts/generate_schemas.py`` after changing a model and
commit the result. With ``--check``, nothing is written: the script fails
when the committed schemas differ from the models, as CI and pre-commit
run it.
"""

import argparse
import json
import sys
from pathlib import Path

from cra_clock.models import EVENT_ADAPTER, Case, ReportDraft, StatusDocument

SCHEMAS_DIR = Path(__file__).resolve().parent.parent / "schemas"


def _without_null_defaults(node: object) -> object:
    """Drop ``"default": null``: the contract has no null.

    Args:
        node: A JSON Schema, or any part of one.

    Returns:
        The same schema without its null defaults.
    """
    if isinstance(node, dict):
        return {
            key: _without_null_defaults(value)
            for key, value in node.items()
            if not (key == "default" and value is None)
        }
    if isinstance(node, list):
        return [_without_null_defaults(item) for item in node]
    return node


def render() -> dict[str, str]:
    """Build every schema from the models, as it is committed.

    Returns:
        The text of each schema file, keyed by file name.
    """
    # Validation mode for every document: the serializer that leaves
    # absent fields out hides the structure of the serialization schema.
    schemas = {
        "case.schema.json": Case.model_json_schema(),
        "event.schema.json": EVENT_ADAPTER.json_schema(),
        "report-draft.schema.json": ReportDraft.model_json_schema(),
        "status.schema.json": StatusDocument.model_json_schema(),
    }
    return {
        name: json.dumps(_without_null_defaults(schema), indent=2) + "\n"
        for name, schema in schemas.items()
    }


def main(
    argv: list[str] | None = None, schemas_dir: Path = SCHEMAS_DIR
) -> None:
    """Write the schemas, or check that the committed ones are current.

    Args:
        argv: The command-line arguments, without the program name.
        schemas_dir: Where the schemas live.

    Raises:
        SystemExit: With ``--check``, when a schema is missing or differs
            from the models.
    """
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument(
        "--check",
        action="store_true",
        help="fail if the committed schemas differ from the models",
    )
    args = parser.parse_args(argv)
    rendered = render()
    if args.check:
        drifted = [
            name
            for name, text in rendered.items()
            if not (schemas_dir / name).is_file()
            or (schemas_dir / name).read_text(encoding="utf-8") != text
        ]
        if drifted:
            sys.exit(
                f"schemas out of date: {', '.join(drifted)}; "
                "run python scripts/generate_schemas.py"
            )
        return
    schemas_dir.mkdir(exist_ok=True)
    for name, text in rendered.items():
        (schemas_dir / name).write_text(text, encoding="utf-8")


if __name__ == "__main__":
    main()
