"""Export an interpreted request or a saved task as a typed STRIPS problem."""

import json
from collections import Counter

from utils.export_pddl import DEFAULT_DOMAIN_NAME, names_for, pddl_name
from utils.object_runtime import ObjectCompiler
from utils.ontology import Atom, Ontology


def object_names(objects: dict[str, str]) -> dict[str, str]:
    # Reserve a prefix to keep encoded names disjoint from ordinary identifiers.
    prefix = "obj-id-"
    normalized_counts = Counter(name.lower() for name in objects)
    result = {}
    for name in objects:
        try:
            normalized = pddl_name(name, "Object")
        except ValueError:
            normalized = ""
        if not normalized or normalized.startswith(prefix) or normalized_counts[normalized] > 1:
            normalized = prefix + name.encode("utf-8").hex()
        result[name] = normalized
    return result


def render_problem(
    ontology: Ontology, task: dict, *, domain: str = DEFAULT_DOMAIN_NAME, name: str = "task"
) -> str:
    initial, goal = ObjectCompiler(ontology).validate_task(task)
    problem_name = pddl_name(name, "Problem")
    domain_name = pddl_name(domain, "Domain")
    types = names_for(ontology.types, "Types")
    predicates = names_for(ontology.predicates, "Predicates")
    objects = object_names(task["objects"])

    def atom_text(atom: Atom) -> str:
        predicate, *args = atom
        return "(" + " ".join([predicates[predicate], *(objects[arg] for arg in args)]) + ")"

    lines = [f"(define (problem {problem_name})", f"  (:domain {domain_name})", "  (:objects"]
    for original, identifier in sorted(objects.items(), key=lambda item: item[1]):
        if original != identifier:
            lines.append(f"    ; {identifier} = {json.dumps(original)}")
        lines.append(f"    {identifier} - {types[task['objects'][original]]}")
    lines.extend(
        [
            "  )",
            "  (:init",
            *(f"    {atom}" for atom in sorted(map(atom_text, initial))),
            "  )",
            "  (:goal (and",
            *(f"    {atom}" for atom in sorted(map(atom_text, goal))),
            "  ))",
            ")",
            "",
        ]
    )
    return "\n".join(lines)
