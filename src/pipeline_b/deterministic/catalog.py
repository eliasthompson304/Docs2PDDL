"""Build rules and preserve a link to the text behind each decision."""


def type_hierarchy(decisions):
    parents = {row["name"]: row["parent"] or None for row in decisions["types"]}
    if len(parents) != len(decisions["types"]) or any(not name for name in parents):
        raise ValueError("Types must have distinct nonempty names")
    ancestry = {}
    for name in parents:
        chain = []
        current = name
        while current is not None:
            if current in chain or current not in parents:
                raise ValueError(f"Invalid parent chain for {name!r}")
            chain.append(current)
            current = parents[current]
        ancestry[name] = chain
    return parents, ancestry


def record_predicate(predicates, label, signature, mutable, ancestry):
    """Use the closest shared type when two actions use different subtypes."""
    if label in predicates:
        previous = predicates[label]
        if len(previous["types"]) != len(signature):
            raise ValueError(f"Inconsistent arity for {label!r}")
        signature = [
            next((kind for kind in ancestry[old] if kind in ancestry[new]), None)
            for old, new in zip(previous["types"], signature)
        ]
        if any(kind is None for kind in signature):
            raise ValueError(f"Incompatible argument types for {label!r}")
        mutable = mutable or previous["mutable"]
    predicates[label] = {"name": label, "types": signature, "mutable": mutable, "meaning": label}


def action_contract(action, roles, passages):
    contract = {
        "version": "1",
        "action": action["name"],
        "types": [],
        "predicates": [],
        "parameters": [{"name": name, "type": typ, "role": name} for name, typ in roles.items()],
        "requires": [],
        "ensures": [],
        "features": [],
        "obligations": [],
        "source_uncertainty": [],
    }
    if action["outcome"] != "deterministic":
        excerpt = passages[action["source"]]
        kind = "conditional_effect" if action["outcome"] == "branch" else "unresolved_binding"
        contract["features"].append(
            {"kind": kind, "text": excerpt["text"], "evidence": [excerpt["id"]]}
        )
    return contract


def assemble(decisions, passages):
    """Derive signatures and mutability from the selected facts and typed roles."""
    parents, ancestry = type_hierarchy(decisions)
    actions = decisions["actions"]
    if not actions or len({action["name"] for action in actions}) != len(actions):
        raise ValueError("Supply one definition per action")

    predicates = {}
    contracts = []
    links = []
    for kind, rows in (("type", decisions["types"]), ("action", actions)):
        for row in rows:
            links.append({"kind": kind, "decision": row, "passage": passages[row["source"]]})
    for action in actions:
        roles = {role["name"].removeprefix("?"): role["type"] for role in action["roles"]}
        if len(roles) != len(action["roles"]) or set(roles.values()) - parents.keys():
            raise ValueError(f"Invalid role declarations in {action['name']!r}")
        links.extend(
            {
                "kind": "role",
                "action": action["name"],
                "decision": role,
                "passage": passages[role["source"]],
            }
            for role in action["roles"]
        )
        contract = action_contract(action, roles, passages)
        for phase, field in (("before", "requires"), ("after", "ensures")):
            for row in action[phase]:
                label = row["fact"]
                arguments = [name.removeprefix("?") for name in row["arguments"]]
                if not label or set(arguments) - roles.keys():
                    raise ValueError(f"Invalid arguments or predicate in {action['name']!r}: {row}")
                signature = [roles[name] for name in arguments]
                mutable = phase == "after"
                record_predicate(predicates, label, signature, mutable, ancestry)
                contract[field].append(
                    {
                        "atom": {
                            "predicate": label,
                            "arguments": ["?" + name for name in arguments],
                        },
                        "truth": row["truth"],
                        "evidence": [passages[row["source"]]["id"]],
                    }
                )
                links.append(
                    {
                        "kind": phase,
                        "action": action["name"],
                        "decision": row,
                        "passage": passages[row["source"]],
                    }
                )
        contracts.append(contract)
    types = [{"name": name, "parent": parent} for name, parent in parents.items()]
    for contract in contracts:
        contract.update(types=types, predicates=list(predicates.values()))
    return contracts, links
