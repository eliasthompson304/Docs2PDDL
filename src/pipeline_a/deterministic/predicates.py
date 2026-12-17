"""Infer each predicate's argument types from all the actions that use it."""

from utils.ontology import Ontology, Predicate


def common_supertype(types: list[str], ontology: Ontology) -> str:
    """Find the narrowest common ancestor for observed predicate arguments."""
    if not types or any(t not in ontology.types for t in types):
        raise ValueError(f"Unknown argument types: {types}")
    cursor = types[0]
    while cursor is not None:
        if all(ontology.is_subtype(t, cursor) for t in types):
            return cursor
        cursor = ontology.types[cursor].parent
    raise ValueError(f"No common type for {types}; needs explicit review")


def check_aliases(all_names, errors, review):
    for name in sorted(all_names):
        if name.startswith("is_") and name[3:] in all_names:
            review.append(
                {
                    "predicates": [name, name[3:]],
                    "issue": "Potential alias; requires semantic equivalence review",
                }
            )
            errors.append(f"Possible duplicate predicate meaning: {name} vs {name[3:]}")


def collect_types(ontology, errors):
    observations: dict[str, list[list[str]]] = {}
    effect_names = set()
    for action in ontology.actions.values():
        for group in ("preconditions", "add_effects", "delete_effects"):
            for atom in getattr(action, group):
                name, *vars_ = atom
                try:
                    arg_types = [action.parameters[arg[1:]] for arg in vars_]
                except KeyError as exc:
                    errors.append(f"{action.name}: undeclared variable {exc}")
                    continue
                if name in observations and len(observations[name]) != len(arg_types):
                    errors.append(f"Conflicting arity for predicate {name}")
                    continue
                observations.setdefault(name, [[] for _ in arg_types])
                for i, typ in enumerate(arg_types):
                    observations[name][i].append(typ)
                if group != "preconditions":
                    effect_names.add(name)
    return observations, effect_names


def register_predicates(ontology, observations, effect_names, review, errors):
    for pred_name, positions in observations.items():
        try:
            signature = tuple(common_supertype(types, ontology) for types in positions)
            mutable = pred_name in effect_names
            ontology.predicates[pred_name] = Predicate(pred_name, signature, mutable)
            review.append(
                {
                    "predicate": pred_name,
                    "issue": "Signature inferred from usage; may be too narrow",
                    "signature": list(signature),
                }
            )
            if not mutable:
                review.append(
                    {
                        "predicate": pred_name,
                        "issue": "Provisional static; may change in undocumented actions",
                    }
                )
        except ValueError as exc:
            errors.append(f"{pred_name}: {exc}")
