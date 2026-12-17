"""Check whether two roles can refer to one object and demand conflicting changes."""

from itertools import product


def ground_atom(claim, binding):
    a = claim["atom"]
    return (a["predicate"], *(binding[v[1:]] for v in a["arguments"]))


def typed_bindings(action, objects, ontology):
    parameters = action["parameters"]
    choices = [
        [o for o, t in objects.items() if ontology.is_subtype(t, p["type"])] for p in parameters
    ]
    for values in product(*choices):
        yield dict(zip((p["name"] for p in parameters), values))


def groundings(predicate, objects, ontology):
    return [
        (predicate.name, *args)
        for args in product(
            *[
                [o for o, t in objects.items() if ontology.is_subtype(t, expected)]
                for expected in predicate.types
            ]
        )
    ]


def alias_conflicts(action, ontology, task=None):
    """Never assume different parameters mean different objects.

    With a fixed task, immutable requirements can prove a binding unreachable.
    Without it, unify opposing guarantees, respecting only formal type/requirements.
    """
    conflicts = []
    if task is not None:
        initial = set(map(tuple, task["initial"]))
        for binding in typed_bindings(action, task["objects"], ontology):
            required = {}
            possible = True
            for c in action["requires"]:
                atom = ground_atom(c, binding)
                if atom in required and required[atom] != c["truth"]:
                    possible = False
                required[atom] = c["truth"]
                if not ontology.predicates[atom[0]].mutable and (atom in initial) != c["truth"]:
                    possible = False
            if not possible:
                continue
            assigned = {}
            for c in action["ensures"]:
                atom = ground_atom(c, binding)
                if atom in assigned and assigned[atom] != c["truth"]:
                    conflicts.append(
                        {"action": action["action"], "binding": binding, "atom": list(atom)}
                    )
                assigned[atom] = c["truth"]
        return conflicts
    parameters = {p["name"]: p["type"] for p in action["parameters"]}
    for left in action["ensures"]:
        for right in action["ensures"]:
            if (
                left["truth"] == right["truth"]
                or left["atom"]["predicate"] != right["atom"]["predicate"]
            ):
                continue
            parents = {v: v for v in parameters}

            def root(v):
                while parents[v] != v:
                    v = parents[v]
                return v

            for a, b in zip(left["atom"]["arguments"], right["atom"]["arguments"]):
                parents[root(a[1:])] = root(b[1:])
            if any(
                not any(
                    all(ontology.is_subtype(t, parameters[v]) for v in parameters if root(v) == r)
                    for t in ontology.types
                )
                for r in {root(v) for v in parameters}
            ):
                continue
            requirements = {}
            possible = True
            for c in action["requires"]:
                key = (c["atom"]["predicate"], *(root(v[1:]) for v in c["atom"]["arguments"]))
                if key in requirements and requirements[key] != c["truth"]:
                    possible = False
                requirements[key] = c["truth"]
            if possible:
                conflicts.append(
                    {"action": action["action"], "aliases": {v: root(v) for v in parameters}}
                )
    return conflicts
