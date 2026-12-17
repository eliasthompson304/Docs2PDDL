"""Export a domain only when the compiler can check it without a task."""

from pyperplan.pddl.parser import Parser
from utils.contract_compiler import compile_contracts
from utils.files import write_json


def export_domain(report_path, contracts, source=None):
    sources = [source] * len(contracts) if source is not None else None
    result = compile_contracts(contracts, sources=sources)
    write_json(report_path.with_suffix(".admission.json"), result)
    if not result["supported"]:
        for diagnostic in result["diagnostics"]:
            print("PDDL unavailable:", diagnostic["message"])
        return
    path = report_path.with_suffix(".pddl")
    parser = Parser("")
    parser.domInput = result["domain_pddl"]
    parser.parse_domain(read_from_file=False)
    path.write_text(result["domain_pddl"], encoding="utf-8")
    print("Saved domain to", path)
