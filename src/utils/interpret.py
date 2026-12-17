"""Turn a request into typed objects, initial facts and goals."""

import json

from utils.contract_schema import STRINGS, TEXT, array, choice, obj
from utils.object_runtime import canonical_fact
from utils.ollama import chat

TASK_SYSTEM = """Translate the user's request into a finite planning problem for the
supplied domain. Use the exact declared type and predicate names and argument order.
Declare each object once. The initial array contains ONLY facts that are true at
the start. Omit false facts completely. Do not list mutually exclusive states
for the same object. A goal that will become true is absent from initial unless
the user says it already holds. Check each initial fact against the starting
situation before returning the JSON. Separate facts true before execution from desired final
facts. A request to do an action usually asks for its result, so do not place that
result in initial state. Put facts that must be false afterward in negative_goal.
Translate only the outcome the user asked for. Preserve its polarity and participants.
Do not substitute another outcome or add goals from action effects, invariants,
or planner convenience. If the requested outcome is unclear, ask what they want.
For a new example scenario, instantiate the objects the request implies and include
setup the user supplies or the description of the scenario establishes. Preserve
supplied tables and observations. Do not compute or invent missing external facts
to make a goal reachable. Explain any implied setup in assumptions. Make a small world for a
standalone exercise. For an existing situation with missing facts that matter,
ask a question instead of inventing the missing state. For ambiguous or unsupported
requests, put a concise question in questions. A fully specified or standalone
example can use closed_world: facts omitted from initial are false. Use partial_world
when initial facts are unknown. Do not propose a plan or change the domain."""


def task_schema(contract):
    types = [row["name"] for row in contract["types"]]
    predicates = [row["name"] for row in contract["predicates"]]
    fact = obj({"predicate": choice(*predicates) if predicates else TEXT, "arguments": STRINGS})
    return obj(
        {
            "objects": array(obj({"id": TEXT, "type": choice(*types) if types else TEXT})),
            "initial": array(fact),
            "goal": array(fact),
            "negative_goal": array(fact),
            "initial_state_semantics": choice("closed_world", "partial_world"),
            "assumptions": STRINGS,
            "questions": STRINGS,
        }
    )


def materialize_request(value):
    objects = {item["id"]: item["type"] for item in value["objects"]}
    if len(objects) != len(value["objects"]):
        raise ValueError("Task extraction used duplicate object IDs")
    return {
        "objects": objects,
        **{
            section: [canonical_fact(fact) for fact in value[section]]
            for section in ("initial", "goal", "negative_goal")
        },
        "initial_state_semantics": value["initial_state_semantics"],
    }


def interpret(model, text, source, catalog, domain_pddl):
    instructions = TASK_SYSTEM + (
        "\nReturn a structured problem only. Use the original labels from the catalog "
        "even when the compiled PDDL uses normalized identifiers."
    )
    prompt = json.dumps(
        {"request": text, "source": source, "catalog": catalog, "domain_pddl": domain_pddl},
        ensure_ascii=False,
    )
    return json.loads(chat(model, instructions, prompt, task_schema(catalog)))
