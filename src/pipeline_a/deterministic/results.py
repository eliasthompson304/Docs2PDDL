"""Check which facts determine the value produced by a calculation."""

import re

from .parameters import atom_variables, normalize_atom


def validate_result_decision(decision):
    answer = decision.get("answer")
    if answer in {"NO", "UNKNOWN"}:
        if (
            set(decision) - {"answer", "output", "name", "arguments"}
            or decision.get("output", "") != ""
            or decision.get("name", "") != ""
            or decision.get("arguments", []) != []
        ):
            raise ValueError("NO/UNKNOWN result review must not contain a result relationship")
        # Optional empty fields carry no decision data; use the canonical branch.
        decision = {"answer": answer}
    elif answer == "YES":
        if set(decision) != {"answer", "output", "name", "arguments"}:
            raise ValueError("YES result review requires output, name, and arguments")
        arguments = decision["arguments"]
        if (
            not isinstance(arguments, list)
            or len(arguments) < 2
            or any(not isinstance(arg, str) or not arg for arg in arguments)
            or not isinstance(decision["output"], str)
            or decision["output"] not in arguments
            or not isinstance(decision["name"], str)
            or not decision["name"]
        ):
            raise ValueError("Invalid computed-result name, arguments, or output parameter")
    else:
        raise ValueError("Invalid computed-result answer")
    return decision


def missing_result_relation(source, proposal: dict, decision: dict) -> tuple[str, ...] | None:
    """Return the missing reviewed fact, not a guess based on the action's effects."""
    if decision in ({"answer": "NO"}, {"answer": "UNKNOWN"}):
        return None
    if (
        not isinstance(decision, dict)
        or set(decision) != {"answer", "output", "name", "arguments"}
        or decision["answer"] != "YES"
    ):
        raise ValueError(f"Invalid computed-result review: {decision!r}")
    name, arguments, output = decision["name"], decision["arguments"], decision["output"]
    if (
        not isinstance(name, str)
        or not name.isidentifier()
        or not isinstance(output, str)
        or not isinstance(arguments, list)
        or not arguments
        or not all(isinstance(arg, str) for arg in arguments)
    ):
        raise ValueError(f"Invalid result relationship: {decision!r}")
    if not re.search(r"\b" + re.escape(name) + r"\b", source):
        raise ValueError(f"Result relationship {name!r} does not appear in the source")
    atom = normalize_atom([name, *arguments], proposal["parameters"])
    output = output.removeprefix("?")
    if "?" + output not in atom[1:]:
        raise ValueError(
            f"Result relationship {atom} does not mention the reviewed output {output!r}"
        )
    if len(set(atom[1:])) < 2:
        raise ValueError(f"Result relationship {atom} needs at least one non-output argument")
    if output not in atom_variables(proposal["add_effects"]):
        raise ValueError(f"Reviewed output {output!r} does not appear in any add effect")
    if any(effect[0] == name for effect in proposal["add_effects"] + proposal["delete_effects"]):
        raise ValueError(f"Result relationship {name} cannot also be an effect of this action")
    if list(atom) in proposal["preconditions"]:
        return None
    if any(condition[0] == name for condition in proposal["preconditions"]):
        raise ValueError(f"Result relationship has conflicting arguments; expected {atom}")
    return atom
