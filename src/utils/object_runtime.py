"""Check that facts use known objects of the right types."""


class ObjectCompiler:
    def __init__(self, ontology):
        self.ontology = ontology

    def validate_world(self, world, *, unresolved_types=()):
        if not isinstance(world, dict) or set(world) != {"objects", "initial"}:
            raise ValueError("World needs exactly objects and initial")
        objects = world["objects"]
        if not isinstance(objects, dict) or any(
            not isinstance(name, str)
            or not name
            or name.startswith("?")
            or not isinstance(typ, str)
            or typ not in self.ontology.types
            for name, typ in objects.items()
        ):
            raise ValueError("objects must map nonempty object IDs to declared types")
        return self.facts(world["initial"], objects, "initial", unresolved_types=unresolved_types)

    def facts(self, atoms, objects, label, *, unresolved_types=()):
        if not isinstance(atoms, list):
            raise ValueError(f"{label}: expected a list of facts")
        facts = set()
        for atom in atoms:
            if not isinstance(atom, list) or not atom or not all(isinstance(v, str) for v in atom):
                raise ValueError(f"{label}: invalid fact {atom!r}")
            pred = self.ontology.predicates.get(atom[0])
            if pred is None or len(atom) != pred.arity + 1:
                raise ValueError(f"{label}: unknown predicate or wrong arity: {atom!r}")
            for obj, expected in zip(atom[1:], pred.types):
                if obj in unresolved_types:
                    continue
                if obj not in objects or not self.ontology.is_subtype(objects[obj], expected):
                    raise ValueError(f"{label}: unknown object or incompatible type: {atom!r}")
            facts.add(tuple(atom))
        return frozenset(facts)

    def validate_task(self, task, *, questions=()):
        if not isinstance(task, dict) or set(task) != {"objects", "initial", "goal"}:
            raise ValueError("Task needs exactly objects, initial, and goal")
        unresolved = {q["object"] for q in questions if q["kind"] == "object_type"}
        initial = self.validate_world(
            {k: task[k] for k in ("objects", "initial")}, unresolved_types=unresolved
        )
        goal = self.facts(task["goal"], task["objects"], "goal", unresolved_types=unresolved)
        if not goal and not questions:
            raise ValueError("Supply at least one goal fact")
        return initial, goal


def canonical_fact(value):
    """Translate the constrained wire format to the existing array schema."""
    if isinstance(value, dict) and set(value) == {"predicate", "arguments"}:
        if not isinstance(value["arguments"], list):
            raise ValueError("Fact arguments must be a list")
        value = [value["predicate"], *value["arguments"]]
    if not isinstance(value, list) or not value or not all(isinstance(v, str) for v in value):
        raise ValueError(f"Invalid fact: {value!r}")
    return list(value)
