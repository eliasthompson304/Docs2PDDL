"""Check a saved domain, build a problem and replay the plan."""

import json

from pyperplan.grounding import ground
from pyperplan.pddl.parser import Parser
from pyperplan.search import breadth_first_search
from utils.contract_compiler import compile_contracts, validate_signed_task
from utils.contract_execution import verify_compiled_plan
from utils.export_problem_pddl import render_problem
from utils.ontology import Ontology, Predicate, Type


def read_domain(path):
    text = path.read_text(encoding="utf-8")
    domain = Parser(str(path)).parse_domain()
    # Use original labels for generated domains, but never trust stale metadata.
    metadata = path.with_suffix(".admission.json")
    if metadata.exists():
        saved = json.loads(metadata.read_text(encoding="utf-8"))
        if saved.get("domain_pddl") == text:
            contracts = saved["original_contracts"]
            catalog = {key: contracts[0][key] for key in ("types", "predicates")}
            return text, catalog, contracts

    types = [
        {"name": t.name, "parent": t.parent.name if t.parent else None}
        for t in domain.types.values()
    ]
    predicates = []
    for predicate in domain.predicates.values():
        if any(len(kinds) != 1 for _, kinds in predicate.signature):
            raise ValueError("Predicates with union types are unsupported")
        predicates.append(
            {"name": predicate.name, "types": [kinds[0].name for _, kinds in predicate.signature]}
        )
    return text, {"types": types, "predicates": predicates}, None


def standalone_problem(domain, catalog, task):
    ontology = Ontology()
    for item in catalog["types"]:
        ontology.add_type(Type(item["name"], item["parent"]))
    for item in catalog["predicates"]:
        ontology.add_predicate(Predicate(item["name"], tuple(item["types"]), True))
    validate_signed_task(task, ontology)
    if task["negative_goal"]:
        raise ValueError("Negative goals need the original .admission.json next to the domain")
    positive = {key: task[key] for key in ("objects", "initial", "goal")}
    return render_problem(ontology, positive, domain=domain.name)


def solve(domain_text, catalog, contracts, task, folder):
    compilation = None
    if contracts:
        compilation = compile_contracts(contracts, task=task)
        if not compilation["supported"]:
            raise ValueError("; ".join(d["message"] for d in compilation["diagnostics"]))
        if compilation["domain_pddl"] != domain_text:
            # Negative goals can require extra predicates for facts that are false.
            if (
                not task["negative_goal"]
                or compile_contracts(contracts).get("domain_pddl") != domain_text
            ):
                raise ValueError("Saved actions disagree with the supplied domain")
            domain_text = compilation["domain_pddl"]
        problem_text = compilation["problem_pddl"]
    else:
        parser = Parser("")
        parser.domInput = domain_text
        domain = parser.parse_domain(read_from_file=False)
        problem_text = standalone_problem(domain, catalog, task)

    domain_path = folder / "domain.pddl"
    problem_path = folder / "problem.pddl"
    domain_path.write_text(domain_text, encoding="utf-8")
    problem_path.write_text(problem_text, encoding="utf-8")
    parser = Parser(str(domain_path), str(problem_path))
    problem = parser.parse_problem(parser.parse_domain())
    world = ground(
        problem, remove_statics_from_initial_state=False, remove_irrelevant_operators=False
    )
    steps = breadth_first_search(world)
    if steps is None:
        return {"status": "no-plan", "plan": None}

    state = world.initial_state
    for step in steps:
        if not step.applicable(state):
            raise ValueError("Replay failed at " + step.name)
        state = step.apply(state)
    plan = [step.name for step in steps]
    replay = {"verified": world.goal_reached(state)}
    if compilation and replay["verified"]:
        replay = verify_compiled_plan(plan, compilation)
    if not replay["verified"]:
        return {"status": "replay_failed", "plan": plan, "replay": replay}
    (folder / "problem.pddl.soln").write_text("".join(step + "\n" for step in plan))
    return {"status": "planned", "plan": plan, "replay": replay}
