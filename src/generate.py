"""Generate JSON reports and export supported PDDL domains without planning."""

import argparse
from pathlib import Path

from pipeline_a import generate as staged
from pipeline_a.deterministic.contracts import to_contracts
from pipeline_b import generate as source_first
from utils.export import export_domain
from utils.files import EXAMPLES
from utils.ollama import MODELS, add_model_option


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="pipeline", required=True)
    a = commands.add_parser("a", help="Discover types, review actions and compile them")
    a.add_argument("--source", type=Path, default=EXAMPLES / "arithmetic_planner.txt")
    a.add_argument("--output", type=Path, help="JSON report path")
    b = commands.add_parser("b", help="Extract rules and evidence directly from documents")
    add_model_option(a)
    add_model_option(b)
    b.add_argument("sources", nargs="*", type=Path, help="Defaults to the three bundled examples")
    b.add_argument("--output", type=Path, required=True, help="New output directory")
    args = parser.parse_args(argv)
    if args.pipeline == "b":
        try:
            # Keep accepting the previous positional Gemma backend.
            if args.sources and str(args.sources[0]) in (*MODELS, "gemma"):
                tag = str(args.sources.pop(0))
                args.model = MODELS[0] if tag == "gemma" else tag
            source_first.run(args.model, args.sources, args.output)
        except OSError as error:
            parser.error(str(error))
        return 0
    output = args.output or Path(f"{args.source.stem}.ontology_report.json")
    if output.resolve() == args.source.resolve() or output.with_suffix(".pddl").resolve() in (
        output.resolve(),
        args.source.resolve(),
    ):
        parser.error("Use separate paths for the source, report and PDDL domain")
    try:
        source = args.source.read_text(encoding="utf-8")
    except (OSError, UnicodeError) as error:
        parser.error(str(error))
    output.parent.mkdir(parents=True, exist_ok=True)
    try:
        report = staged.run(source, output, args.model)
    except (OSError, ValueError) as error:
        parser.exit(1, f"{error}\n")
    if report["status"] != "completed":
        return 1
    export_domain(output, to_contracts(report))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
