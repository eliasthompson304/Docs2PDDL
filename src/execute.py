"""Test a saved PDDL domain against a document and a natural-language request."""

import argparse
from pathlib import Path
from tempfile import mkdtemp

from pyperplan.pddl.errors import ParseError
from pyperplan.pddl.tree_visitor import SemanticError
from utils.files import write_json
from utils.interpret import interpret, materialize_request
from utils.ollama import add_model_option
from utils.planning import read_domain, solve


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("domain", type=Path)
    parser.add_argument("document", type=Path)
    parser.add_argument("request")
    parser.add_argument("--output", type=Path, help="New directory for the problem and report")
    add_model_option(parser)
    args = parser.parse_args(argv)
    folder = args.output
    if folder is None:
        folder = Path(mkdtemp(prefix="docs2pddl-"))
    else:
        try:
            folder.mkdir(parents=True)
        except OSError as error:
            parser.error(str(error))
    print("Results:", folder)
    report = {"request": args.request, "model": args.model}
    try:
        domain, catalog, contracts = read_domain(args.domain)
        source = args.document.read_text(encoding="utf-8")
        if not source.strip() or not args.request.strip():
            raise ValueError("Supply a nonempty document and request")
        value = interpret(args.model, args.request, source, catalog, domain)
        report["interpretation"] = value
        if value["questions"]:
            print(*value["questions"], sep="\n")
            report["status"] = "clarification_needed"
            return 1
        for assumption in value["assumptions"]:
            print("Assumption:", assumption)
        task = materialize_request(value)
        write_json(folder / "task.json", task)
        result = solve(domain, catalog, contracts, task, folder)
        report.update(result)
        if result["status"] != "planned":
            print(result["status"])
            return 1
        print("\n".join(result["plan"]) or "The goal already holds.")
        return 0
    except (
        OSError,
        ValueError,
        KeyError,
        TypeError,
        ParseError,
        SemanticError,
        SyntaxError,
    ) as error:
        report.update(status="error", error=str(error))
    finally:
        write_json(folder / "report.json", report)
    print(report["error"])
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
