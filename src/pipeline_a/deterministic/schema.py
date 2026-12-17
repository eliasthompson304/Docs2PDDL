"""JSON formats for the answers requested at each stage."""


def discovery_schema() -> dict:
    return {
        "type": "object",
        "additionalProperties": False,
        "properties": {
            "types": {"type": "array", "items": {"type": "string"}},
            "actions": {"type": "array", "items": {"type": "string"}},
        },
        "required": ["types", "actions"],
    }


def subtype_schema() -> dict:
    return {
        "type": "object",
        "additionalProperties": False,
        "properties": {"answer": {"type": "string", "enum": ["YES", "NO", "UNKNOWN"]}},
        "required": ["answer"],
    }


def result_relation_schema() -> dict:
    # The schema uses an object at the root. Conditional field
    # requirements are checked in results.py rather than using a root-level union.
    return {
        "type": "object",
        "additionalProperties": False,
        "properties": {
            "answer": {"type": "string", "enum": ["YES", "NO", "UNKNOWN"]},
            "output": {"type": "string"},
            "name": {"type": "string"},
            "arguments": {"type": "array", "items": {"type": "string"}},
        },
        "required": ["answer"],
    }


def action_schema() -> dict:
    atom = {"type": "array", "items": {"type": "string"}, "minItems": 2}
    return {
        "type": "object",
        "additionalProperties": False,
        "properties": {
            "parameters": {"type": "object", "additionalProperties": {"type": "string"}},
            "preconditions": {"type": "array", "items": atom},
            "add_effects": {"type": "array", "items": atom},
            "delete_effects": {"type": "array", "items": atom},
        },
        "required": ["parameters", "preconditions", "add_effects", "delete_effects"],
    }


def missing_parameter_schema(type_names) -> dict:
    return {
        "type": "object",
        "additionalProperties": False,
        "properties": {
            "types": {
                "type": "object",
                "additionalProperties": {"type": "string", "enum": type_names},
            },
        },
        "required": ["types"],
    }
