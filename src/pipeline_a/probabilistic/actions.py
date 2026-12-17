"""Draft an explanation for each action, then review it against the document."""

import json

from .models import ask
from .results import review_result_relation


def review_action_answers(model, source, action_name: str, parents: dict, answers: dict) -> dict:
    """Keep the primary model's corrected prose and its explicit computed-result decision."""
    context = f"""ORIGINAL SOURCE (authority; may describe multiple actions):
{source}
VALIDATED TYPE HIERARCHY:
{json.dumps(parents, indent=2)}
ACTION: {action_name}
DRAFT ACTION ANSWERS (may contain mistakes):
{json.dumps(answers, indent=2)}

Review this action against the original source. Correct mistakes and omissions;
do not merely repeat the draft. Include a requirement or effect only if the
source supports it for this action or explicitly makes it shared. Preserve
source-defined predicate names and argument order. Do not invent restrictions,
action-completion facts, or changes to facts that the source leaves unchanged.
If information is absent or attribution is unclear, say UNKNOWN.
"""
    print(f"=== 3.5 Gemma REVIEW {action_name}: MEANING AND PARAMETERS ===", flush=True)
    meaning = ask(
        model,
        context
        + """
Return the complete corrected answers to 3.1 (purpose and outcome) and 3.2
(each parameter, its role, and most specific validated type). A change to an
existing object's state does not by itself produce an output parameter.
If a required type is absent from the hierarchy, say NEW_TYPE_REQUIRED.
Answer in plain English, not formal action JSON or a list of edits.
""",
    )
    print(f"=== 3.6 Gemma REVIEW {action_name}: CONDITIONS AND TRANSITIONS ===", flush=True)
    behavior = ask(
        model,
        context
        + f"""
REVIEWED MEANING AND PARAMETERS:
{meaning}

Return the complete corrected answers to 3.3 (all conditions that must already
hold) and 3.4 (what becomes false, becomes true, and remains unchanged).
Distinguish parameter types from state requirements. Include source-defined
input/output result relationships and explicitly stated value constraints;
a result's type alone does not determine its value. Use the reviewed parameter
names consistently. Answer in plain English, not formal action JSON or a list
of edits.
""",
    )
    reviewed = {"meaning_and_parameters": meaning, "preconditions_and_transitions": behavior}
    reviewed["result_relation"] = review_result_relation(model, source, action_name, reviewed)
    return reviewed


def describe_actions(model, source, parents, action_names, results):
    for action_name in action_names:
        context = f"""SOURCE DOCUMENTATION:\n{source}
VALIDATED TYPE HIERARCHY:\n{json.dumps(parents, indent=2)}
TYPE DESCRIPTIONS:\n{json.dumps(results["type_descriptions"], indent=2)}
ACTION: {action_name}
The source may describe several actions. Attribute a condition or effect to
this action only when supported for it or explicitly stated to be shared.
If attribution is unclear, say UNKNOWN.
"""
        print(f"=== 3.1/3.2 ACTION {action_name}: MEANING AND PARAMETERS ===", flush=True)
        meaning = ask(
            model,
            context
            + f"""
3.1 Based on the source, what does {action_name} do? Describe its purpose
and the outcome it produces.

3.2 What inputs does {action_name} require, and what outputs, if any, does it produce?
For each, give a short parameter name, role (input/output), and MOST SPECIFIC
applicable type from the extracted types. If missing, say NEW_TYPE_REQUIRED.
Don't invent restrictions. Answer 3.1 and 3.2 separately.""",
        )

        print(f"=== 3.3/3.4 ACTION {action_name}: CONDITIONS AND TRANSITIONS ===", flush=True)
        behavior = ask(
            model,
            context
            + f"""
PRIOR ANSWERS ABOUT THIS ACTION:\n{meaning}

3.3 What conditions, states, or requirements must ALREADY be true before
{action_name} can validly or safely take place, according to the source?
Distinguish input types from current-state requirements; don't invent rules.

3.4 When {action_name} succeeds, what changes about the system?
(a) What was true before that is no longer true afterward?
(b) What becomes true afterward that was not true before?
(c) What relevant facts or relationships remain unchanged?
Only describe source-supported changes. Don't write add/delete effect JSON.
Answer 3.3 and 3.4 separately.""",
        )
        draft = {
            "meaning_and_parameters": meaning,
            "preconditions_and_transitions": behavior,
        }
        results["initial_actions"][action_name] = draft
        results["actions"][action_name] = review_action_answers(
            model, source, action_name, parents, draft
        )
