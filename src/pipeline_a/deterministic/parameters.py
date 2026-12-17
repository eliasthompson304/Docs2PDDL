"""Match the variables in facts with the parameters an action declares."""


def normalize_atom(atom: list[str], parameters: dict[str, str]) -> tuple[str, ...]:
    """Repair only unambiguous syntax: bare declared variables -> ?variable."""
    pred, *args = atom
    normalized = []
    for arg in args:
        variable = arg[1:] if arg.startswith("?") else arg
        if variable not in parameters:
            raise ValueError(f"Undeclared variable {arg!r} in {atom!r}")
        normalized.append("?" + variable)
    return (pred, *normalized)


def normalize_parameters(parameters: dict[str, str]) -> dict[str, str]:
    """Canonicalize ?x and x to x; reject conflicting type declarations."""
    normalized: dict[str, str] = {}
    for name, type_name in parameters.items():
        if not isinstance(name, str) or not isinstance(type_name, str):
            raise ValueError("Parameter names and types must be strings")
        clean_name = name.removeprefix("?")
        if not clean_name or clean_name.startswith("?"):
            raise ValueError(f"Invalid parameter name: {name!r}")
        if clean_name in normalized and normalized[clean_name] != type_name:
            raise ValueError(f"Conflicting types for parameter {clean_name!r}")
        normalized[clean_name] = type_name
    return normalized


def atom_variables(atoms: list[list[str]]) -> set[str]:
    return {arg.removeprefix("?") for atom in atoms for arg in atom[1:]}


def missing_parameters(proposal: dict) -> set[str]:
    atoms = proposal["preconditions"] + proposal["add_effects"] + proposal["delete_effects"]
    return atom_variables(atoms) - set(proposal["parameters"])


def output_variables(proposal: dict) -> set[str]:
    """Find variables used only in add effects, not necessarily computed outputs."""
    return atom_variables(proposal["add_effects"]) - atom_variables(
        proposal["preconditions"] + proposal["delete_effects"]
    )


def check_parameters(proposal, type_names):
    """Normalize the declared variables before looking for missing ones."""
    if not isinstance(proposal["parameters"], dict):
        raise ValueError("Invalid parameter mapping")
    parameters = normalize_parameters(proposal["parameters"])
    proposal["parameters"] = parameters
    if any(v not in type_names for v in parameters.values()):
        raise ValueError("Invalid parameter type")
    for field_name in ("preconditions", "add_effects", "delete_effects"):
        raw_atoms = proposal[field_name]
        if not isinstance(raw_atoms, list) or not all(
            isinstance(atom, list) and len(atom) >= 2 and all(isinstance(v, str) for v in atom)
            for atom in raw_atoms
        ):
            raise ValueError(f"Invalid {field_name} atoms")

    return parameters


def apply_repair(proposal, missing, answer):
    parameters = proposal["parameters"]
    supplied = normalize_parameters(answer["types"])
    if set(supplied) != missing:
        raise ValueError(f"Parameter repair must resolve exactly {sorted(missing)}")
    parameters = normalize_parameters({**parameters, **supplied})
    proposal["parameters"] = parameters

    return parameters
