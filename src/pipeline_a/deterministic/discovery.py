"""Check and normalize type and action names."""

import re


def validate_vocabulary(data):
    if set(data) != {"types", "actions"}:
        raise ValueError("Discovery response has unexpected fields")
    for kind in ("types", "actions"):
        names = data[kind]
        if not isinstance(names, list) or not names:
            raise ValueError(f"No {kind} extracted")
        if kind == "types":
            names = [
                re.sub(r"\s+", "_", name.strip()) if isinstance(name, str) else name
                for name in names
            ]
            data[kind] = names
        if len(names) != len(set(names)):
            raise ValueError(f"Duplicate names in {kind}: {names}")
        if kind == "actions":
            validate_action_names(names)
            continue
        for name in names:
            if not isinstance(name, str) or not re.fullmatch(r"[A-Za-z][A-Za-z0-9_]*", name):
                raise ValueError(f"Invalid extracted {kind} name: {name!r}")
    if set(data["types"]) & set(data["actions"]):
        raise ValueError("Name ambiguously classified as both type and action")
    return data


def validate_action_names(action_names: list[str]) -> None:
    """Accept nonempty free-form labels; semantic support is reviewed downstream."""
    for action_name in action_names:
        if not isinstance(action_name, str) or not action_name.strip():
            raise ValueError(f"Invalid extracted actions name: {action_name!r}")
