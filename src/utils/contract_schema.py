"""Describe the JSON fields of an action and check their shapes."""

FEATURE_KINDS = (
    "conditional_effect",
    "nondeterministic_outcome",
    "disjunction",
    "quantification",
    "numeric",
    "object_creation",
    "execution_obligation",
    "invariant",
    "unresolved_binding",
)
TEXT = {"type": "string"}
BOOL = {"type": "boolean"}


def array(s):
    return {"type": "array", "items": s}


def obj(s):
    return {"type": "object", "properties": s, "required": list(s), "additionalProperties": False}


def choice(*s):
    return {"type": "string", "enum": list(s)}


STRINGS = array(TEXT)
ATOM = obj({"predicate": TEXT, "arguments": STRINGS})
CLAIM = obj({"atom": ATOM, "truth": BOOL, "evidence": STRINGS})
COMMON = {
    "types": array(obj({"name": TEXT, "parent": {"anyOf": [TEXT, {"type": "null"}]}})),
    "predicates": array(obj({"name": TEXT, "types": STRINGS, "meaning": TEXT, "mutable": BOOL})),
    "action": TEXT,
    "parameters": array(obj({"name": TEXT, "type": TEXT, "role": TEXT})),
}
LEGACY_OBLIGATION = obj(
    {
        "text": TEXT,
        "evidence": STRINGS,
        "accounting": TEXT,
        "disposition": choice("ACCOUNTED", "BLOCKING", "UNRESOLVED"),
    }
)
LEGACY_SCHEMA = obj(
    {
        **COMMON,
        "obligations": array(LEGACY_OBLIGATION),
        "unsupported_or_uncertain": STRINGS,
        "requires": array(CLAIM),
        "ensures": array(CLAIM),
    }
)
CONTRACT_SCHEMA = obj(
    {
        **COMMON,
        "version": choice("1"),
        "requires": array(CLAIM),
        "ensures": array(CLAIM),
        "obligations": array(
            obj(
                {
                    "text": TEXT,
                    "evidence": STRINGS,
                    "role": choice("context", "permission", "frame", "type_scope", "execution"),
                    "representation": choice(
                        "nonoperative", "frame", "types", "claims", "unsupported"
                    ),
                    "references": STRINGS,
                }
            )
        ),
        "features": array(obj({"kind": choice(*FEATURE_KINDS), "text": TEXT, "evidence": STRINGS})),
        "source_uncertainty": array(
            obj({"scope": choice("execution", "context"), "text": TEXT, "evidence": STRINGS})
        ),
    }
)


def schema_errors(value, schema, path="contract"):
    """Same small strict JSON-schema subset used by the existing extractor."""
    if "anyOf" in schema:
        return (
            []
            if any(not schema_errors(value, s, path) for s in schema["anyOf"])
            else [path + ": no matching schema"]
        )
    typ = schema["type"]
    if not {
        "object": isinstance(value, dict),
        "array": isinstance(value, list),
        "string": isinstance(value, str),
        "boolean": type(value) is bool,
        "null": value is None,
    }[typ]:
        return [path + ": expected " + typ]
    errors = []
    if "enum" in schema and value not in schema["enum"]:
        errors.append(path + ": unknown statement form/value")
    if typ == "object":
        expected = set(schema["properties"])
        if set(value) != expected:
            errors.append(path + ": missing/extra fields " + str(sorted(set(value) ^ expected)))
        for k in expected & set(value):
            errors += schema_errors(value[k], schema["properties"][k], path + "." + k)
    elif typ == "array":
        for i, v in enumerate(value):
            errors += schema_errors(v, schema["items"], f"{path}[{i}]")
    return errors
