"""Turn reviewed descriptions into actions and check that they fit together."""

from .parameters import normalize_atom, output_variables
from .predicates import check_aliases, collect_types, register_predicates
from .results import missing_result_relation


def prepare_facts(source, action_name, proposal, decision, review):
    """Normalize variable names and check any computed result against its source."""
    parameters = proposal["parameters"]
    groups = {
        field_name: [normalize_atom(atom, parameters) for atom in proposal[field_name]]
        for field_name in ("preconditions", "add_effects", "delete_effects")
    }
    proposal.update(
        {field_name: [list(atom) for atom in atoms] for field_name, atoms in groups.items()}
    )
    relation_atom = missing_result_relation(source, proposal, decision)
    if relation_atom is not None:
        groups["preconditions"].append(relation_atom)
        proposal["preconditions"].append(list(relation_atom))
    if decision["answer"] in {"NO", "UNKNOWN"}:
        candidates = sorted(output_variables(proposal))
        if candidates:
            issue = (
                f"Result review says {decision['answer']} with variables used only in add effects: "
                f"{', '.join(candidates)}. Check for unconstrained outputs."
            )
            review.append({"action": action_name, "output_variables": candidates, "issue": issue})
            raise ValueError(issue)
        if decision["answer"] == "UNKNOWN":
            review.append(
                {
                    "action": action_name,
                    "issue": "Computed result unclear in source; no relation added",
                }
            )
    return groups


def finish_compilation(
    ontology, seen_predicates, proposed, result_relation_answers, errors, review
):
    """Infer signatures, validate the finished ontology and record diagnostics."""
    check_aliases(seen_predicates, errors, review)
    if not errors:
        observations, effect_names = collect_types(ontology, errors)
    if errors:
        return {
            "valid": False,
            "errors": errors,
            "proposals": proposed,
            "result_relation_answers": result_relation_answers,
            "ontology": None,
            "review_required": review,
        }

    register_predicates(ontology, observations, effect_names, review, errors)
    if not errors:
        try:
            ontology.validate()
        except ValueError as exc:
            errors.append(str(exc))
    if errors:
        return {
            "valid": False,
            "errors": errors,
            "proposals": proposed,
            "result_relation_answers": result_relation_answers,
            "ontology": ontology.to_dict(),
            "review_required": review,
        }
    print("=== 4.2 CANDIDATE ONTOLOGY PASSED STRUCTURAL VALIDATION ===")
    return {
        "valid": True,
        "errors": [],
        "proposals": proposed,
        "result_relation_answers": result_relation_answers,
        "ontology": ontology.to_dict(),
        "review_required": review,
        "semantic_fidelity_verified": False,
    }
