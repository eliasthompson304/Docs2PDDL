"""Describe the JSON reply and flag fields that do not match it."""

from utils.contract_schema import BOOL, STRINGS, TEXT, array, choice, obj


def schema_for(passages):
    source = choice(*passages)
    fact = obj({"fact": TEXT, "arguments": STRINGS, "truth": BOOL, "source": source})
    role = obj({"name": TEXT, "type": TEXT, "source": source})
    action = obj(
        {
            "name": TEXT,
            "source": source,
            "roles": array(role),
            "before": array(fact),
            "after": array(fact),
            "outcome": choice("deterministic", "branch", "uncertain"),
        }
    )
    return obj(
        {
            "types": array(obj({"name": TEXT, "parent": TEXT, "source": source})),
            "actions": array(action),
        }
    )


def schema_errors(value, schema, path="response"):
    """Validate the small JSON Schema subset used here without an extra dependency."""
    if "anyOf" in schema:
        if any(not schema_errors(value, option, path) for option in schema["anyOf"]):
            return []
        return [f"{path}: no matching allowed schema"]
    typ = schema["type"]
    matches = {
        "object": isinstance(value, dict),
        "array": isinstance(value, list),
        "string": isinstance(value, str),
        "boolean": isinstance(value, bool),
        "null": value is None,
    }
    if not matches[typ]:
        return [f"{path}: expected {typ}"]
    errors = []
    if "enum" in schema and value not in schema["enum"]:
        errors.append(f"{path}: value outside enum")
    if typ == "object":
        expected = set(schema["properties"])
        if set(value) != expected:
            errors.append(f"{path}: missing/extra fields: {sorted(set(value) ^ expected)}")
        for key in expected & set(value):
            errors.extend(schema_errors(value[key], schema["properties"][key], path + "." + key))
    elif typ == "array":
        for i, item in enumerate(value):
            errors.extend(schema_errors(item, schema["items"], f"{path}[{i}]"))
    return errors
