"""Discover names, check the hierarchy, review actions and compile a candidate."""

import json
from pathlib import Path

from utils.ollama import DEFAULT_MODEL
from utils.ontology import Action, Ontology, Type

from .deterministic.compiler import finish_compilation, prepare_facts
from .deterministic.discovery import validate_vocabulary
from .deterministic.hierarchy import analyze_subtypes, validate_parents
from .deterministic.parameters import apply_repair, check_parameters, missing_parameters
from .probabilistic.actions import describe_actions
from .probabilistic.discovery import discover_vocabulary
from .probabilistic.proposals import ask_missing_types, propose_action
from .probabilistic.subtypes import ask_relationships, recheck_relationships

MAX_REPAIRS = 2


def build_hierarchy(model, source, type_names, results):
    pairwise = ask_relationships(model, source, type_names, results)
    results["pairwise_subtypes"] = {f"{a} -> {b}": v for (a, b), v in pairwise.items()}

    # STEP 2.3: deterministic consistency and hierarchy construction.
    # Only disputed comparisons are re-asked, never arbitrary parent edges.
    for round_no in range(MAX_REPAIRS + 1):
        parents, errors, disputed = analyze_subtypes(pairwise, type_names)
        results["hierarchy_checks"].append(
            {
                "stage": f"pairwise_validation_{round_no}",
                "errors": errors,
                "derived_parents": parents,
            }
        )
        print(f"=== HIERARCHY VALIDATION {round_no}: {errors or 'PASS'} ===")
        if not errors:
            break
        if round_no == MAX_REPAIRS:
            results["status"] = "blocked_inconsistent_subtypes"
            return None
        changes = recheck_relationships(
            model, source, results["type_descriptions"], pairwise, disputed, errors
        )
        results["repairs"].append({"round": round_no + 1, "changes": changes})
        if not any(c["before"] != c["after"] for c in changes):
            print("=== REPAIR MADE NO PROGRESS; STOPPING ===")
            results["status"] = "blocked_no_progress"
            results["pairwise_subtypes"] = {f"{a} -> {b}": v for (a, b), v in pairwise.items()}
            return None

    # STEP 2.4: a final deterministic validation before asking about actions.
    final_errors = validate_parents(parents, type_names)
    results["hierarchy_checks"].append(
        {
            "stage": "final_parent_validation",
            "derived_parents": parents,
            "errors": final_errors,
        }
    )
    results["pairwise_subtypes"] = {f"{a} -> {b}": v for (a, b), v in pairwise.items()}
    if final_errors:
        print(f"=== FINAL HIERARCHY VALIDATION FAILED: {final_errors} ===")
        results["status"] = "blocked_invalid_derived_hierarchy"
        return None
    results["validated_parents"] = parents
    results["hierarchy_review"] = "Skipped: pairwise validation and derivation used instead."
    print(f"=== VALID DERIVED HIERARCHY: {json.dumps(parents)} ===")
    return parents


def compile_ontology(model, source, type_names, parents: dict, answers: dict) -> dict:
    """Compile candidates; normalize syntax, inspect completeness, validate.

    No domain-specific predicate or action is inserted by Python. Review flags
    distinguish structural validity from source-level semantic correctness.
    """
    proposed, errors, review = {}, [], []
    result_relation_answers = {}
    ontology = Ontology(types={name: Type(name, parent) for name, parent in parents.items()})
    seen_predicates: set[str] = set()
    for action_name, response in answers.items():
        if not isinstance(response, dict) or response.get("result_relation") is None:
            errors.append(
                f"{action_name}: missing result_relation decision; run the action review before compiling"
            )
            continue
        decision = response["result_relation"]
        result_relation_answers[action_name] = decision
        proposal = propose_action(model, action_name, parents, response, seen_predicates)
        proposed[action_name] = proposal
        try:
            parameters = check_parameters(proposal, type_names)
            missing = missing_parameters(proposal)
            if missing:
                answer = ask_missing_types(
                    model, source, type_names, action_name, response, parameters, missing
                )
                parameters = apply_repair(proposal, missing, answer)
            groups = prepare_facts(source, action_name, proposal, decision, review)
            ontology.actions[action_name] = Action(action_name, dict(parameters), **groups)
            seen_predicates.update(atom[0] for atoms in groups.values() for atom in atoms)
        except (KeyError, TypeError, ValueError, IndexError) as exc:
            errors.append(f"{action_name}: {exc}")

    return finish_compilation(
        ontology, seen_predicates, proposed, result_relation_answers, errors, review
    )


def save(results: dict, output: Path):
    output.write_text(json.dumps(results, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"Saved results to {output.resolve()}")


def run(source: str, output: Path, model=DEFAULT_MODEL) -> dict:
    results = {
        "model": model,
        "discovery_model": model,
        "compiler_model": model,
        "action_review_model": model,
        "discovery": None,
        "type_descriptions": {},
        "pairwise_subtypes": {},
        "hierarchy_checks": [],
        "repairs": [],
        "hierarchy_review": None,
        "validated_parents": None,
        "initial_actions": {},
        "actions": {},
        "compilation": None,
        "status": "in_progress",
    }
    try:
        discovery = validate_vocabulary(discover_vocabulary(model, source))
        results["discovery"] = discovery
        type_names = list(discovery["types"])
        action_names = list(discovery["actions"])

        parents = build_hierarchy(model, source, type_names, results)
        if parents is None:
            return results
        describe_actions(model, source, parents, action_names, results)
        print("=== 4. COMPILE ACTIONS AND REGISTER PREDICATES ===")
        results["compilation"] = compile_ontology(
            model, source, type_names, parents, results["actions"]
        )
        results["status"] = (
            "completed" if results["compilation"]["valid"] else "blocked_invalid_compilation"
        )
        return results
    except Exception as exc:
        results["status"] = "failed"
        results["error"] = f"{type(exc).__name__}: {exc}"
        raise
    finally:
        save(results, output)
