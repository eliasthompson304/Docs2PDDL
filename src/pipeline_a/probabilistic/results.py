"""Ask whether a named relationship determines a computed value."""

from ..deterministic.results import validate_result_decision
from ..deterministic.schema import result_relation_schema
from .models import ask


def review_result_relation(model, source, action_name: str, reviewed: dict) -> dict:
    print(f"=== 3.7 Gemma REVIEW {action_name}: COMPUTED RESULT ===", flush=True)
    context = f"""SOURCE:
{source}
ACTION: {action_name}
REVIEWED DESCRIPTION: {reviewed["meaning_and_parameters"]}
"""
    if "preconditions_and_transitions" in reviewed:
        context += f"""REVIEWED CONDITIONS AND TRANSITIONS: {reviewed["preconditions_and_transitions"]}
"""
    decision = ask(
        model,
        context
        + """
First, does the action compute a new value? A fact about an existing object
such as resolved(ticket) is a state change. For a state change with no
computed value, answer NO. If a value is computed but its defining predicate
is missing, answer UNKNOWN. If a named predicate in the source determines a
computed value for this action, answer YES and copy that predicate name and
all its parameters in source order, including the output. For "output", give
the single parameter name from "arguments" that represents the result.
For NO or UNKNOWN, omit output/name/arguments or leave them empty.
Return JSON.
""",
        result_relation_schema(),
    )
    return validate_result_decision(decision)
