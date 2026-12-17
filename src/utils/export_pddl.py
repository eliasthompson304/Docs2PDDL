"""Export a compiled ontology or generator report as a typed STRIPS domain."""

import re

from utils.ontology import Atom, Ontology

DEFAULT_DOMAIN_NAME = "ontoexecute"


def pddl_name(name: str, context: str) -> str:
    if not re.fullmatch(r"[A-Za-z][A-Za-z0-9_-]*", name):
        raise ValueError(f"{context}: invalid PDDL identifier {name!r}")
    return name.lower()


def names_for(names, context: str) -> dict[str, str]:
    result = {}
    used = {}
    for name in names:
        normalized = pddl_name(name, context)
        if normalized in used:
            raise ValueError(f"{context}: {used[normalized]!r} and {name!r} collide in PDDL")
        used[normalized] = name
        result[name] = normalized
    return result


def render_domain(ontology: Ontology, name: str = DEFAULT_DOMAIN_NAME) -> str:
    """Serialize an ontology validated by the candidate loader."""
    domain = pddl_name(name, "Domain")
    types = names_for(ontology.types, "Types")
    predicates = names_for(ontology.predicates, "Predicates")
    actions = names_for(ontology.actions, "Actions")
    reserved = {"and", "not", "or", "imply", "exists", "forall", "when", "either"}
    for predicate in predicates.values():
        if predicate in reserved:
            raise ValueError(f"Predicate {predicate!r} is reserved in PDDL")

    def type_order(name: str) -> tuple[int, str]:
        depth = 0
        parent = ontology.types[name].parent
        while parent is not None:
            depth += 1
            parent = ontology.types[parent].parent
        return depth, types[name]

    lines = [f"(define (domain {domain})", "  (:requirements :strips :typing)", "  (:types"]
    for name in sorted(types, key=type_order):
        parent = ontology.types[name].parent
        if types[name] == "object":
            if parent is not None:
                raise ValueError("The built-in PDDL type 'object' cannot have a parent")
            continue
        parent_name = "object" if parent is None else types[parent]
        lines.append(f"    {types[name]} - {parent_name}")
    lines.extend(["  )", "  (:predicates"])
    for name in sorted(predicates, key=predicates.__getitem__):
        signature = ontology.predicates[name].types
        tokens = [predicates[name], *(f"?arg{i} - {types[t]}" for i, t in enumerate(signature, 1))]
        lines.append("    (" + " ".join(tokens) + ")")
    lines.append("  )")

    for name in sorted(actions, key=actions.__getitem__):
        action = ontology.actions[name]
        variables = names_for(action.parameters, f"{name} parameters")
        parameters = " ".join(
            f"?{variables[var]} - {types[t]}" for var, t in action.parameters.items()
        )

        def atom_text(atom: Atom) -> str:
            predicate, *args = atom
            return (
                "("
                + " ".join([predicates[predicate], *(f"?{variables[arg[1:]]}" for arg in args)])
                + ")"
            )

        preconditions = sorted({atom_text(atom) for atom in action.preconditions})
        adds = sorted({atom_text(atom) for atom in action.add_effects})
        deletes = sorted({atom_text(atom) for atom in action.delete_effects})
        lines.extend(
            [
                "",
                f"  (:action {actions[name]}",
                f"    :parameters ({parameters})",
                "    :precondition (and",
                *(f"      {atom}" for atom in preconditions),
                "    )",
                "    :effect (and",
                *(f"      {atom}" for atom in adds),
                *(f"      (not {atom})" for atom in deletes),
                "    )",
                "  )",
            ]
        )
    return "\n".join([*lines, ")", ""])
