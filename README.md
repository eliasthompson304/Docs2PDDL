# Docs2PDDL

Turn written procedures into planning domains written in PDDL (Planning Domain Definition Language), then ask for a plan in plain English. Gemma reads the procedure and the request locally through Ollama. Pyperplan searches for a sequence of actions, and Docs2PDDL replays it to check that it reaches the goal.

| Pipeline | How it reads the document | What you can inspect |
| --- | --- | --- |
| [A · Staged](src/pipeline_a/) | Discovers types, checks their hierarchy and reviews each action before compilation. | Intermediate answers, hierarchy checks and repairs |
| [B · Source-first](src/pipeline_b/) | Numbers the passages and asks for the rules and their supporting passages together. | Action definitions and links back to the source text |

Both pipelines save JSON reports and export PDDL when the domain can compile without a specific task. You can also test an existing domain directly with [execute.py](src/execute.py).

[Quick start](#quick-start) · [Generate a domain](#generate) · [Test a saved domain](#test-a-saved-domain) · [Presentation results](results/README.md) · [Code and checks](#code-and-checks)

## Quick start

Copy this entire `Docs2PDDL` directory. You need Python 3.10 or newer, a running Ollama server and one local Gemma model. No API key, environment file or pip install is required. The [bundled Pyperplan 2.1 source](src/pyperplan/) includes its [GPL v3 or later license](src/pyperplan/COPYING).

Open the Ollama app or start `ollama serve` in a separate terminal. From the Docs2PDDL directory, download the default model once.

```sh
ollama pull gemma4:12b
```

To use the smaller model instead, run `ollama pull gemma4:e4b` and add `--model gemma4:e4b` to each command. The two models are independent. You only need the one you select. Check installed tags with `ollama list`.

Both pipelines, JSON punctuation repair and request interpretation use the selected model through `127.0.0.1:11434/api/chat`. All model calls stay on the machine. After the model download, the workflow runs offline.

Run one command at a time on the same Ollama server. Each pipeline waits for a reply before its next request, but separate processes can compete for memory or queue behind each other. Pipeline A prints each stage as it starts.

### Try the lamp example

```sh
python src/generate.py b examples/lamp.txt --output runs/lamp
python src/execute.py runs/lamp/lamp.pddl examples/lamp.txt "There is one lamp named desk. It starts unlit. Make desk lit." --output runs/plan
```

The first command reads [the lamp procedure](examples/lamp.txt). Once it writes `runs/lamp/lamp.pddl`, run the second command. A successful plan for this example takes one step.

```text
(switchon desk)
```

Generated names can vary. Check `runs/plan/task.json` to confirm that the lamp starts unlit and the goal is to make it lit. Use fresh output paths when repeating a run.

## Generate

Pipeline A discovers types, checks their hierarchy, reviews each action and compiles the reviewed answers. Its output argument names a report file.

```sh
python src/generate.py a --source examples/arithmetic_planner.txt --output runs/a/arithmetic.json
```

Pipeline B extracts rules with citations and builds a catalog. Its output argument names a new directory. Supply one or more documents with distinct filenames, or omit them to use the three files in `examples/sources`.

```sh
python src/generate.py b --model gemma4:e4b examples/sources/ceramics.txt --output runs/b
```

Pipeline B's manifest records hashes of the Python files in this copy of `src`.

Use fresh output paths for each run. Look in the extraction report for Pipeline A's `status` or Pipeline B's `extraction_error`. After successful extraction, `*.admission.json` records compiler checks and the original rules. If a check fails, read `diagnostics`. For example, a negative precondition can require a fixed set of objects and known starting facts before export. A successful export also writes `*.pddl`. Neither command searches for a plan.

## Test a saved domain

Use a domain that was successfully exported. Replace the paths and request below with a matching example.

```sh
python src/execute.py runs/a/arithmetic.pddl examples/arithmetic_planner.txt \
  "Start at 2. The reusable right-hand operands are 3 and 4. The available result facts are 2 + 3 = 5 and 5 × 4 = 20. Make 20 current." \
  --output runs/test
```

The local Gemma model reads the document, domain, catalog and request. Check the interpretation and assumptions in `report.json`. If the model asks for clarification, rerun with the missing details and a fresh output directory. Omit `--output` to use a temporary directory.

Pyperplan searches the typed STRIPS problem and replays the steps. The output includes `task.json`, `domain.pddl`, `problem.pddl` and, for a verified plan, `problem.pddl.soln`. An empty solution means the goal already holds. A plan verifies the formal rules, which can still differ from the document's meaning.

Keep the matching `*.admission.json` beside the domain to use original labels and replay against the original action rules. For negative goals the compiler can add predicates to the output copy of the domain. The input file stays unchanged. A standalone domain uses its PDDL labels and supports positive goals with a fully specified starting state. The standalone reader targets the typed STRIPS subset generated here.

## Code and checks

Start at `src/generate.py` to choose a pipeline. Both `src/pipeline_a` and `src/pipeline_b` use the same layout.

| Location | Responsibility |
| --- | --- |
| `generate.py` | Coordinates the stages, handles retries and records results. |
| `probabilistic/` | Builds prompts, sends model requests and receives replies. |
| `deterministic/` | Parses and checks supplied data, applies fixed rules and builds the domain representation. These modules can be imported with only the Python standard library and the local source tree. |

In Pipeline A, for example, `probabilistic/proposals.py` asks for an action. The rules in `deterministic/parameters.py` identify missing variables. If any are missing, `generate.py` asks the model for their types and passes the reply back to the rules for validation.

In Pipeline B, `deterministic/passages.py` assigns passage IDs. The model selects evidence in `probabilistic/extract.py`, then `deterministic/catalog.py` assembles the rules and links them to the passages.

Shared code in `src/utils` handles the ontology, PDDL export and planning. Start at `src/execute.py` to test an existing domain.

Run the offline tests with simulated model replies and the real compiler and planner.

```sh
PYTHONPATH=src python -m unittest discover -s tests -b
```

## Local files

Use `runs/` for generated reports, domains and plans. Git ignores that folder, Python bytecode and tool caches. The [historical results](results/results.json) stay in `results/` so they travel with the project.

Python normally creates `__pycache__` folders when it imports modules. To keep the working tree free of these folders, run scripts with `python -B` or set `PYTHONDONTWRITEBYTECODE=1` in your shell.
