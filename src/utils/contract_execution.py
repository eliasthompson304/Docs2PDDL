"""Independent interpreter for ORIGINAL signed Boolean contracts.

States are complete, closed-world sets of original positive atoms. Partial or
inconsistent observations must be rejected at the compatibility boundary.
"""

from utils.candidate_loader import build_candidate
from utils.object_runtime import ObjectCompiler


def _atom(claim, binding):
    atom = claim["atom"]
    return (atom["predicate"], *(binding[a[1:]] for a in atom["arguments"]))


def _requirements(action, binding):
    values = {}
    for claim in action["requires"]:
        fact = _atom(claim, binding)
        if fact in values and values[fact] != claim["truth"]:
            return None
        values[fact] = claim["truth"]
    return values


def contract_applicable(action, binding, state):
    if not isinstance(state, (set, frozenset)) or any(
        not isinstance(a, tuple) or not a or not all(isinstance(v, str) for v in a) for a in state
    ):
        raise ValueError(
            "Original execution requires a complete closed-world set of positive atoms"
        )
    if (
        action.get("features")
        or action.get("unsupported_or_uncertain")
        or any(
            o.get("representation") == "unsupported"
            or o.get("disposition", "ACCOUNTED") != "ACCOUNTED"
            for o in action.get("obligations", [])
        )
        or any(u["scope"] == "execution" for u in action.get("source_uncertainty", []))
    ):
        raise ValueError("Original contract contains unsupported execution semantics")
    if set(binding) != {p["name"] for p in action["parameters"]}:
        raise ValueError("Incomplete or extra original binding")
    values = _requirements(action, binding)
    return values is not None and all((fact in state) == truth for fact, truth in values.items())


def apply_contract(action, binding, state):
    if not contract_applicable(action, binding, state):
        raise ValueError("Original contract not applicable")
    assignments = {}
    for claim in action["ensures"]:
        fact = _atom(claim, binding)
        if fact in assignments and assignments[fact] != claim["truth"]:
            raise ValueError("Contradictory simultaneous original guarantees")
        assignments[fact] = claim["truth"]
    return frozenset(
        (set(state) - {a for a, t in assignments.items() if not t})
        | {a for a, t in assignments.items() if t}
    )


def signed_goal_satisfied(task, state):
    return set(map(tuple, task["goal"])) <= state and not (
        set(map(tuple, task.get("negative_goal", []))) & state
    )


def project_compiled_state(state, compilation, original_task):
    """Reject broken complements instead of turning missing truth into falsehood."""
    from itertools import product

    maps = compilation["symbol_map"]
    originals = compilation["original_contracts"][0]
    types = {t["name"]: t["parent"] for t in originals["types"]}

    def subtype(actual, expected):
        while actual is not None:
            if actual == expected:
                return True
            actual = types[actual]
        return False

    reverse_pred = {v: k for k, v in maps["predicates"].items()}
    reverse_obj = {v: k for k, v in maps["objects"].items()}
    generated = set(compilation["generated_symbols"].values())
    projected = set()
    for fact in state:
        if fact[0] in generated:
            continue
        if fact[0] not in reverse_pred or any(o not in reverse_obj for o in fact[1:]):
            raise ValueError("Unknown compiled fact")
        projected.add((reverse_pred[fact[0]], *(reverse_obj[o] for o in fact[1:])))
    for predicate in originals["predicates"]:
        if predicate["name"] not in compilation["generated_symbols"]:
            continue
        for args in product(
            *[
                [o for o, t in original_task["objects"].items() if subtype(t, expected)]
                for expected in predicate["types"]
            ]
        ):
            fact = (predicate["name"], *args)
            positive = (maps["predicates"][fact[0]], *(maps["objects"][o] for o in args))
            complement = (compilation["generated_symbols"][fact[0]], *positive[1:])
            if (positive in state) == (complement in state):
                raise ValueError("Complement inconsistent or unknown: " + str(fact))
    # Reuse fact typing/arity checks, including generated predicates.
    model = build_candidate(compilation["ontology"])
    ObjectCompiler(model).facts(
        [list(f) for f in state], compilation["task"]["objects"], "replay state"
    )
    return frozenset(projected)


def verify_compiled_plan(plan, compilation, original_task=None):
    """Replay backend step names using reversible maps and both semantic models."""
    result = {"verified": False, "steps": [], "goal_reached": False}
    try:
        if not compilation["supported"] or compilation["task"] is None:
            raise ValueError("No successful task compilation")
        task = compilation["original_task"] if original_task is None else original_task
        if task != compilation["original_task"]:
            raise ValueError("Replay task differs from compiled original task")
        original_state = frozenset(map(tuple, task["initial"]))
        compiled_state = frozenset(map(tuple, compilation["task"]["initial"]))
        if project_compiled_state(compiled_state, compilation, task) != original_state:
            raise ValueError("Initial projection mismatch")
        maps = compilation["symbol_map"]
        reverse_actions = {v.lower(): k for k, v in maps["actions"].items()}
        reverse_objects = {v.lower(): k for k, v in maps["objects"].items()}
        originals = {a["action"]: a for a in compilation["original_contracts"]}
        for step in plan:
            name = step if isinstance(step, str) else step.name
            tokens = name.strip("()").split()
            label = reverse_actions[tokens[0].lower()]
            action = originals[label]
            if len(tokens) != len(action["parameters"]) + 1:
                raise ValueError("Plan arity mismatch")
            binding = {
                p["name"]: reverse_objects[o.lower()]
                for p, o in zip(action["parameters"], tokens[1:])
            }
            # Original binding types are checked independently of backend acceptance.
            raw = {
                "types": {t["name"]: t for t in action["types"]},
                "predicates": {
                    p["name"]: {k: p[k] for k in ("name", "types", "mutable")}
                    for p in action["predicates"]
                },
                "actions": {},
            }
            original_model = build_candidate(raw)
            if any(
                not original_model.is_subtype(task["objects"][binding[p["name"]]], p["type"])
                for p in action["parameters"]
            ):
                raise ValueError("Plan binding type mismatch")
            lowered = compilation["ontology"]["actions"][maps["actions"][label]]
            variables = maps["action_parameters"][label]
            machine_binding = {variables[v]: maps["objects"][o] for v, o in binding.items()}

            def instantiate(atoms):
                return {tuple([a[0], *(machine_binding[v[1:]] for v in a[1:])]) for a in atoms}

            pre = instantiate(lowered["preconditions"])
            applicable = contract_applicable(action, binding, original_state)
            if applicable != (pre <= compiled_state):
                raise ValueError("Applicability correspondence failed")
            if not applicable:
                raise ValueError("Inapplicable plan step")
            adds, deletes = (
                instantiate(lowered["add_effects"]),
                instantiate(lowered["delete_effects"]),
            )
            if adds & deletes:
                raise ValueError("Conflicting grounded compiled assignments")
            original_state = apply_contract(action, binding, original_state)
            compiled_state = frozenset((compiled_state - deletes) | adds)
            if project_compiled_state(compiled_state, compilation, task) != original_state:
                raise ValueError("Successor correspondence failed")
            result["steps"].append({"action": label, "binding": binding, "correspondence": True})
        if not set(map(tuple, compilation["task"]["goal"])) <= compiled_state:
            raise ValueError("Compiled goal not reached")
        if not signed_goal_satisfied(task, original_state):
            raise ValueError("Original signed goal not reached")
        result.update(
            verified=True, goal_reached=True, final_state=[list(a) for a in sorted(original_state)]
        )
    except (ValueError, KeyError, TypeError, IndexError) as exc:
        result["error"] = str(exc)
    return result
