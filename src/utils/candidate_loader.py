"""Load and check the types, predicates and actions in a candidate."""

from utils.ontology import Action, Ontology, Predicate, Type, validate_action_effects


def build_candidate(data: dict) -> Ontology:
    """Accept a saved generator report or its compilation.ontology object.

    This validates structure; it does not infer meanings or verify source fidelity.
    The generator already normalizes parameter keys to x and atom arguments to ?x.
    """
    if isinstance(data, dict) and "compilation" in data:
        compilation = data["compilation"]
        if not isinstance(compilation, dict) or compilation.get("valid") is not True:
            raise ValueError("Candidate must have compilation.valid = true")
        data = compilation.get("ontology")
    if not isinstance(data, dict) or set(data) != {"types", "predicates", "actions"}:
        raise ValueError("Expected a compiled ontology with types, predicates, and actions")
    if any(not isinstance(items, dict) for items in data.values()):
        raise ValueError("Types, predicates, and actions must be objects keyed by name")

    def definitions(section, fields):
        for name, item in data[section].items():
            if (
                not isinstance(name, str)
                or not name
                or not isinstance(item, dict)
                or set(item) != set(fields)
                or item.get("name") != name
            ):
                raise ValueError(f"Invalid {section} definition: {name!r}; expected {fields}")
            yield name, item

    ontology = Ontology()
    for name, item in definitions("types", ("name", "parent")):
        parent = item["parent"]
        if parent is not None and (not isinstance(parent, str) or parent not in data["types"]):
            raise ValueError(f"{name}: unknown parent {parent!r}")
        ontology.add_type(Type(name, parent))
    for name in ontology.types:
        seen = set()
        current = name
        while current is not None:
            if current in seen:
                raise ValueError(f"Inheritance cycle at {current}")
            seen.add(current)
            current = ontology.types[current].parent

    for name, item in definitions("predicates", ("name", "types", "mutable")):
        signature = item["types"]
        if not isinstance(signature, list) or any(
            not isinstance(t, str) or t not in ontology.types for t in signature
        ):
            raise ValueError(f"{name}: invalid predicate signature")
        if type(item["mutable"]) is not bool:
            raise ValueError(f"{name}: mutable must be a boolean")
        ontology.add_predicate(Predicate(name, tuple(signature), item["mutable"]))

    groups = ("preconditions", "add_effects", "delete_effects")
    for name, item in definitions("actions", ("name", "parameters", *groups)):
        parameters = item["parameters"]
        if not isinstance(parameters, dict) or any(
            not isinstance(var, str)
            or not var
            or var.startswith("?")
            or not isinstance(t, str)
            or t not in ontology.types
            for var, t in parameters.items()
        ):
            raise ValueError(f"{name}: invalid canonical parameters (expected x, not ?x)")
        atoms = {}
        for group in groups:
            if not isinstance(item[group], list):
                raise ValueError(f"{name}.{group}: expected atom list")
            atoms[group] = []
            for atom in item[group]:
                if (
                    not isinstance(atom, list)
                    or not atom
                    or not all(isinstance(t, str) for t in atom)
                ):
                    raise ValueError(f"{name}.{group}: invalid atom {atom!r}")
                predicate = ontology.predicates.get(atom[0])
                if predicate is None or len(atom) != predicate.arity + 1:
                    raise ValueError(f"{name}: unknown predicate or wrong arity in {atom!r}")
                if group != "preconditions" and not predicate.mutable:
                    raise ValueError(f"{name}: immutable effect {atom!r}")
                for term, expected in zip(atom[1:], predicate.types):
                    if not term.startswith("?") or term[1:] not in parameters:
                        raise ValueError(f"{name}: unbound variable {term!r}")
                    if not ontology.is_subtype(parameters[term[1:]], expected):
                        raise ValueError(f"{name}: {term} incompatible with {predicate.name}")
                atoms[group].append(tuple(atom))
        validate_action_effects(name, **atoms)
        ontology.add_action(Action(name, dict(parameters), **atoms))
    return ontology
