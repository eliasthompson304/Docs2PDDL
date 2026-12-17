"""Deterministic compatibility boundary for fixed-universe signed contracts.

Only successful loader AND PDDL export checks constitute backend compatibility.
The returned task is positive-only. Original inputs remain separate and untouched.
"""

from copy import deepcopy

from utils.action_contract import (
    raw_ontology,
    validate_contract_bindings,
    validate_contract_structure,
)
from utils.bindings import alias_conflicts, groundings
from utils.candidate_loader import build_candidate
from utils.normalize import identifiers, normalize_contract
from utils.object_runtime import ObjectCompiler


def validate_signed_task(task, ontology, needs_negative=False):
    """Validate original task input, before passing a positive-only task downstream.

    Legacy positive-only tasks without initial_state_semantics retain the existing
    complete closed-world interpretation: omitted facts are false. Introducing a
    negative requirement or goal requires explicit initial_state_semantics equal
    to closed_world. partial_world always returns insufficient-initial-state;
    omitted observations are never compiled into known falsehoods.
    """
    if (
        not isinstance(task, dict)
        or not {"objects", "initial", "goal"} <= task.keys()
        or task.keys() - {"objects", "initial", "goal", "negative_goal", "initial_state_semantics"}
    ):
        raise ValueError(
            "Signed task needs objects, initial, goal and optional negative_goal/initial_state_semantics"
        )
    semantics = task.get("initial_state_semantics")
    if semantics not in (None, "closed_world", "partial_world"):
        raise ValueError("Unknown initial-state interpretation")
    if semantics == "partial_world" or (
        (needs_negative or task.get("negative_goal")) and semantics != "closed_world"
    ):
        raise ValueError(
            "insufficient-initial-state: negative literals require explicit closed_world; partial observations are unsupported"
        )
    validator = ObjectCompiler(ontology)
    initial = validator.validate_world({k: task[k] for k in ("objects", "initial")})
    positive = validator.facts(task["goal"], task["objects"], "goal")
    negative = validator.facts(task.get("negative_goal", []), task["objects"], "negative_goal")
    if positive & negative:
        raise ValueError("Contradictory signed goals")
    if not positive and not negative:
        raise ValueError("Supply at least one signed goal")
    return initial, positive, negative


def compile_actions(result, raw, negative):
    """Represent false facts with extra predicates when the planner needs them."""
    maps = result["symbol_map"]
    data = raw_ontology(result["normalized_contracts"][0])
    complements = {p: "compiler-not-" + maps["predicates"][p].lower() for p in sorted(negative)}
    result["generated_symbols"] = complements
    for p, generated in complements.items():
        pred = raw["predicates"][p]
        data["predicates"][generated] = {
            "name": generated,
            "types": [maps["types"][t] for t in pred["types"]],
            "mutable": pred["mutable"],
        }
    inverse_predicates = {v: k for k, v in maps["predicates"].items()}

    def literal(claim):
        return [claim["atom"]["predicate"], *claim["atom"]["arguments"]]

    for action in result["normalized_contracts"]:
        out = {
            "name": action["action"],
            "parameters": {p["name"]: p["type"] for p in action["parameters"]},
            "preconditions": [],
            "add_effects": [],
            "delete_effects": [],
        }
        for c in action["requires"]:
            atom = literal(c)
            if not c["truth"]:
                atom[0] = complements[inverse_predicates[atom[0]]]
            out["preconditions"].append(atom)
        for c in action["ensures"]:
            atom = literal(c)
            source_predicate = inverse_predicates[atom[0]]
            out["add_effects" if c["truth"] else "delete_effects"].append(atom)
            if source_predicate in complements:
                out["delete_effects" if c["truth"] else "add_effects"].append(
                    [complements[source_predicate], *atom[1:]]
                )
        # Requirements are before-state; guarantees are simultaneous after-state.
        # Exact before=true/after=true assignments are mechanically redundant.
        kept = []
        for atom in out["add_effects"]:
            if atom in out["preconditions"]:
                result["normalizations"].append(
                    {
                        "kind": "redundant-add",
                        "action": action["action"],
                        "atom": atom,
                        "reason": "Already required true; no conflicting final assignment",
                    }
                )
            else:
                kept.append(atom)
        out["add_effects"] = kept
        data["actions"][out["name"]] = out
    return data, complements


def compile_task(task, maps, raw_model, complements):
    """Translate objects and facts into the same names used by the domain."""
    object_map = identifiers(list(task["objects"]))
    maps["objects"] = object_map

    def translate(a):
        return [maps["predicates"][a[0]], *(object_map[o] for o in a[1:])]

    initial = [translate(a) for a in task["initial"]]
    positive_initial = set(map(tuple, task["initial"]))
    for p, generated in complements.items():
        for a in groundings(raw_model.predicates[p], task["objects"], raw_model):
            if a not in positive_initial:
                initial.append([generated, *(object_map[o] for o in a[1:])])
    compiled_task = {
        "objects": {object_map[o]: maps["types"][t] for o, t in task["objects"].items()},
        "initial": initial,
        "goal": [translate(a) for a in task["goal"]]
        + [
            [complements[a[0]], *(object_map[o] for o in a[1:])]
            for a in task.get("negative_goal", [])
        ],
    }
    return compiled_task


def compile_contracts(contracts, task=None, sources=None):
    """Compile one or more actions sharing exactly the same declared vocabulary."""
    result = {
        "ontology": None,
        "task": None,
        "original_contracts": deepcopy(contracts),
        "original_task": deepcopy(task),
        "normalized_contracts": [],
        "symbol_map": {},
        "generated_symbols": {},
        "normalizations": [],
        "evidence_store": {},
        "evidence_references": {},
        "diagnostics": [],
        "supported": False,
        "structural_valid": False,
        "loader_valid": False,
        "export_valid": False,
    }

    def fail(code, message, **details):
        result["diagnostics"].append({"code": code, "message": message, **details})

    if not isinstance(contracts, list) or not contracts:
        fail("structure", "Expected a nonempty list of action contracts")
        return result
    if sources is not None and (not isinstance(sources, list) or len(sources) != len(contracts)):
        fail("structure", "sources must align one-to-one with contracts")
        return result
    for i, c in enumerate(contracts):
        errors = validate_contract_structure(
            c, sources[i] if sources else None
        ) + validate_contract_bindings(c)
        for e in dict.fromkeys(errors):
            fail("structure", e, action_index=i)
    if result["diagnostics"]:
        return result
    result["structural_valid"] = True
    for i, c in enumerate(contracts):
        n = normalize_contract(c, sources[i] if sources else None)
        result["normalized_contracts"].append(n["normalized_contract"])
        result["normalizations"].extend(n["normalizations"])
        result["evidence_store"].update(n["evidence_store"])
        result["evidence_references"].update(n["evidence_references"])
        if i == 0:
            result["symbol_map"] = n["symbol_map"]
        else:
            for group in ("types", "predicates"):
                if c[group] != contracts[0][group]:
                    fail("vocabulary", "Actions must share identical vocabulary declarations")
        # Legacy ambiguous strings remain blockers, not automatically classified prose.
        for text in c.get("unsupported_or_uncertain", []):
            fail("legacy-ambiguous", text, action_index=i)
        for feature in c.get("features", []):
            fail(
                "unsupported-" + feature["kind"],
                feature["text"],
                evidence=feature["evidence"],
                action_index=i,
            )
        for uncertainty in c.get("source_uncertainty", []):
            if uncertainty["scope"] == "execution":
                fail("source-uncertainty", uncertainty["text"], action_index=i)
        for o in c["obligations"]:
            if (
                "disposition" in o
                and (o["disposition"] != "ACCOUNTED" or not o["accounting"].strip())
            ) or o.get("representation") == "unsupported":
                fail("unsupported-obligation", o["text"], evidence=o["evidence"], action_index=i)
    if result["diagnostics"]:
        return result
    # Normalize action names together, so case/punctuation collisions are reversible.
    action_names = [c["action"] for c in contracts]
    if len(set(action_names)) != len(action_names):
        fail("structure", "Duplicate action label")
        return result
    action_map = identifiers(action_names)
    result["symbol_map"]["actions"] = action_map
    result["symbol_map"]["action_parameters"] = {}
    for original, n in zip(contracts, result["normalized_contracts"]):
        if n["action"] != action_map[original["action"]]:
            result["normalizations"].append(
                {
                    "kind": "identifier",
                    "namespace": "actions",
                    "source_label": original["action"],
                    "machine": action_map[original["action"]],
                }
            )
        n["action"] = action_map[original["action"]]
        result["symbol_map"]["action_parameters"][original["action"]] = identifiers(
            [p["name"] for p in original["parameters"]]
        )
    raw = raw_ontology(contracts[0])
    raw_model = build_candidate(raw)
    negative = {c["atom"]["predicate"] for a in contracts for c in a["requires"] if not c["truth"]}
    if task is not None:
        try:
            validate_signed_task(task, raw_model, bool(negative))
            negative.update(a[0] for a in task.get("negative_goal", []))
        except (ValueError, TypeError, KeyError) as exc:
            fail(
                "insufficient-initial-state"
                if "insufficient-initial-state" in str(exc)
                else "task",
                str(exc),
            )
            return result
    elif negative:
        fail(
            "insufficient-initial-state",
            "Negative precondition compilation needs a fixed task with explicit closed_world",
        )
        return result
    for action in contracts:
        conflicts = alias_conflicts(action, raw_model, task)
        if conflicts:
            fail(
                "alias-conflict",
                "Contradictory simultaneous guarantees for a permitted applicable binding",
                conflicts=conflicts,
            )
    if result["diagnostics"]:
        return result
    data, complements = compile_actions(result, raw, negative)
    compiled_task = None
    if task is not None:
        compiled_task = compile_task(task, result["symbol_map"], raw_model, complements)
    try:
        from utils.export_pddl import render_domain
        from utils.export_problem_pddl import render_problem

        ontology = build_candidate(data)
        result["loader_valid"] = True
        result["domain_pddl"] = render_domain(ontology)
        if compiled_task is not None:
            result["problem_pddl"] = render_problem(ontology, compiled_task)
        result["export_valid"] = True
    except (ValueError, TypeError) as exc:
        fail("backend", str(exc))
        return result
    result.update(ontology=data, task=compiled_task, supported=True)
    return result
