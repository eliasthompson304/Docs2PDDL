"""Run source-first extraction for each document and record the batch."""

from hashlib import sha256

from utils.export import export_domain
from utils.files import EXAMPLES, SRC, write_json

from .deterministic.catalog import assemble
from .deterministic.passages import sentences
from .deterministic.schema import schema_errors, schema_for
from .probabilistic.extract import ask_decisions


def extract(path, model):
    source = path.read_text()
    passages = sentences(source)
    report = {
        "model": model,
        "source": source,
        "source_name": path.name,
        "source_sha256": sha256(source.encode()).hexdigest(),
        "passages": passages,
        "calls": [],
    }
    schema = schema_for(passages)
    try:
        value = ask_decisions(model, passages, schema, report["calls"])
        report["decisions"] = value
        errors = schema_errors(value, schema)
        if errors:
            raise ValueError("; ".join(errors))
        report["contracts"], report["evidence_links"] = assemble(value, passages)
    except (ValueError, KeyError, TypeError, OSError) as error:
        report["extraction_error"] = str(error)
    return report


def pipeline_hashes():
    return {
        str(path.relative_to(SRC)): sha256(path.read_bytes()).hexdigest()
        for path in sorted(SRC.rglob("*.py"))
    }


def run(model, sources, output):
    output.mkdir(parents=True)
    before = pipeline_hashes()
    manifest = {"model": model, "pipeline_before": before, "reports": []}
    for path in sources or sorted((EXAMPLES / "sources").glob("*.txt")):
        print(f"{manifest['model']} {path.stem}", flush=True)
        report = extract(path, model)
        destination = output / (path.stem + ".json")
        write_json(destination, report)
        manifest["reports"].append(destination.name)
        if "contracts" in report:
            print("catalog assembled", flush=True)
            export_domain(destination, report["contracts"], report["source"])
        else:
            print(report["extraction_error"], flush=True)
    manifest["pipeline_unchanged"] = before == pipeline_hashes()
    write_json(output / "manifest.json", manifest)
    if not manifest["pipeline_unchanged"]:
        raise RuntimeError("Pipeline files changed during extraction")
