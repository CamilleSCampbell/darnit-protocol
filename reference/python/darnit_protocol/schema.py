"""Minimal JSON Schema validator (the subset used by darnit schemas).

Standard library only, so the reference implementation has no dependencies.
Supported keywords: type, const, enum, pattern, minLength, minimum, maximum,
minItems, uniqueItems, items, required, properties, additionalProperties.
"""
import json
import re
from pathlib import Path

SCHEMA_DIR = Path(__file__).resolve().parents[3] / "schemas"

_TYPES = {
    "object": dict,
    "array": list,
    "string": str,
    "boolean": bool,
    "null": type(None),
}


def _is_type(value, name):
    if name == "integer":
        return isinstance(value, int) and not isinstance(value, bool)
    if name == "number":
        return isinstance(value, (int, float)) and not isinstance(value, bool)
    return isinstance(value, _TYPES[name])


def validate(value, schema, path="$"):
    """Return a list of error strings (empty when valid)."""
    errors = []
    if "type" in schema:
        types = schema["type"] if isinstance(schema["type"], list) else [schema["type"]]
        if not any(_is_type(value, t) for t in types):
            return [f"{path}: expected {'/'.join(types)}"]
    if "const" in schema and value != schema["const"]:
        errors.append(f"{path}: must equal {schema['const']!r}")
    if "enum" in schema and value not in schema["enum"]:
        errors.append(f"{path}: must be one of {schema['enum']}")
    if isinstance(value, str):
        if "minLength" in schema and len(value) < schema["minLength"]:
            errors.append(f"{path}: too short")
        if "pattern" in schema and not re.search(schema["pattern"], value):
            errors.append(f"{path}: does not match {schema['pattern']}")
    if _is_type(value, "number"):
        if "minimum" in schema and value < schema["minimum"]:
            errors.append(f"{path}: below minimum {schema['minimum']}")
        if "maximum" in schema and value > schema["maximum"]:
            errors.append(f"{path}: above maximum {schema['maximum']}")
    if isinstance(value, list):
        if "minItems" in schema and len(value) < schema["minItems"]:
            errors.append(f"{path}: needs at least {schema['minItems']} items")
        if schema.get("uniqueItems"):
            seen = [json.dumps(v, sort_keys=True) for v in value]
            if len(seen) != len(set(seen)):
                errors.append(f"{path}: items must be unique")
        if "items" in schema:
            for i, item in enumerate(value):
                errors += validate(item, schema["items"], f"{path}[{i}]")
    if isinstance(value, dict):
        for key in schema.get("required", []):
            if key not in value:
                errors.append(f"{path}: missing {key}")
        props = schema.get("properties", {})
        for key, item in value.items():
            if key in props:
                errors += validate(item, props[key], f"{path}.{key}")
            elif schema.get("additionalProperties") is False:
                errors.append(f"{path}: unexpected field {key}")
    return errors


def load_schema(name):
    return json.loads((SCHEMA_DIR / name).read_text(encoding="utf-8"))


REACTION_SCHEMA = load_schema("reaction.v0.1.schema.json")
STUDY_SCHEMA = load_schema("study.v0.1.schema.json")


def validate_reaction(r):
    return validate(r, REACTION_SCHEMA)


def validate_study(s):
    return validate(s, STUDY_SCHEMA)


OPERATOR_SCHEMA = load_schema("operator.v0.1.schema.json")
HEAD_SCHEMA = load_schema("head.v0.1.schema.json")


def validate_operator(record):
    return validate(record, OPERATOR_SCHEMA)


def validate_head(signed_head):
    return validate(signed_head, HEAD_SCHEMA)


def validate_result(result):
    return validate(result, load_schema("result.v0.1.schema.json"))
