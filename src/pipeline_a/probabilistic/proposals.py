"""Ask for formal actions and the types of any undeclared variables."""

import json

from ..deterministic.schema import action_schema, missing_parameter_schema
from .models import COMPILER_SYSTEM, ask


def propose_action(model, action_name, parents, response, seen_predicates):
    prompt = f"""VALIDATED TYPE HIERARCHY:
{json.dumps(parents, indent=2)}
ACTION: {action_name}
REVIEWED ACTION ANSWERS (sole authority for this action):
{json.dumps(response, indent=2)}
PREDICATE NAMES ALREADY PROPOSED BY OTHER ACTIONS: {sorted(seen_predicates)}

Translate the reviewed answers into parameters, preconditions, add_effects,
delete_effects. Preserve their meaning exactly, even if you suspect a domain
mistake. Source-based correction belongs to the source reviewer and has already occurred.
Do not infer additional requirements or correct predicate names from your
knowledge of the action. Do not invent content for UNKNOWN or NEW_TYPE_REQUIRED.
Use JSON atoms [predicate_name, "?variable", ...], and include EVERY variable
used by any atom in parameters, including output/result variables.
The parameters field is a flat JSON object mapping each variable name to its
exact type from the hierarchy. For example, if "?item" has type "Item",
write "parameters": {{"item": "Item"}}. Use the actual action's names and types.
Encode the reviewed requirements as preconditions. For a YES result_relation
include its exact predicate and ordered arguments as a precondition; for NO or
UNKNOWN do not invent one. Encode facts becoming true as add_effects and facts
becoming false as delete_effects.
Leave unchanged facts out of effects. Preserve explicitly named predicates;
reuse an already-proposed name only for the same described property when no
explicit predicate name is given in the reviewed answers.
Return ONLY parameters, preconditions, add_effects, delete_effects.
"""
    print(f"=== 4.1 FORMALIZE ACTION {action_name} ===", flush=True)
    return ask(model, prompt, action_schema(), system=COMPILER_SYSTEM)


def ask_missing_types(model, source, type_names, action_name, response, parameters, missing):
    print(
        f"=== 4.1a RESOLVE UNDECLARED PARAMETERS {action_name}: {sorted(missing)} ===", flush=True
    )
    return ask(
        model,
        f"""SOURCE:
{source}
REVIEWED ACTION ANSWERS:
{json.dumps(response, indent=2)}
DECLARED PARAMETERS:
{json.dumps(parameters)}
REFERENCED BUT UNDECLARED VARIABLES: {sorted(missing)}
For each named missing variable, give its exact type from the validated type
list {type_names}. Do not introduce any new variables or guess unsupported types.
Return JSON {{"types": {{"variable_name": "TypeName"}}}}.
""",
        missing_parameter_schema(type_names),
    )
