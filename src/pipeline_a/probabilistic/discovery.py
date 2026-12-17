"""Find the names of types and actions in the source."""

from ..deterministic.schema import discovery_schema
from .models import ask


def discover_vocabulary(model, source) -> dict:
    """Stage 1: discover names only; do not supply a target vocabulary."""

    print("=== 1. Gemma TYPE AND ACTION VOCABULARY DISCOVERY ===", flush=True)
    prompt = f"""SOURCE DOCUMENTATION:\n{source}

Extract the domain TYPES and ACTIONS explicitly described in the documentation.
A TYPE is a category of entities or values (including explicitly named
subtypes). An ACTION is an operation that can execute or change state.
Use concise names for source-supported types and actions. Names may be
normalized or paraphrased and need not occur verbatim in the source.
For type names containing multiple words, replace spaces between words with
underscores (for example, 'Whole Number' becomes 'Whole_Number').
Do not treat an action's parameter names, properties, states, constraints,
or generic words (such as 'operation') as types or actions.
Do not invent types or actions absent from the source.
Return JSON with only 'types' (list of names) and 'actions' (list of names).
"""
    return ask(model, prompt, discovery_schema())
