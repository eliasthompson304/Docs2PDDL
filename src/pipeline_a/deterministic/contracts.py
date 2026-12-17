"""Translate staged actions into the same signed rules as Pipeline B."""


def to_contracts(report):
    compilation = report.get("compilation") or {}
    if not compilation.get("valid"):
        return []
    ontology = compilation["ontology"]
    predicates = [dict(row, meaning=name) for name, row in ontology["predicates"].items()]
    contracts = []
    for name, action in ontology["actions"].items():

        def literal(row, truth, group):
            return {
                "atom": {"predicate": row[0], "arguments": row[1:]},
                "truth": truth,
                "evidence": [f"Staged output: {name} {group}"],
            }

        contracts.append(
            {
                "version": "1",
                "action": name,
                "types": list(ontology["types"].values()),
                "predicates": predicates,
                "parameters": [
                    dict(name=k, type=v, role=k) for k, v in action["parameters"].items()
                ],
                "requires": [
                    literal(row, True, "preconditions") for row in action["preconditions"]
                ],
                "ensures": [
                    literal(row, truth, group)
                    for group, truth in [("add_effects", True), ("delete_effects", False)]
                    for row in action[group]
                ],
                "features": [],
                "obligations": [],
                "source_uncertainty": [],
            }
        )
    return contracts
