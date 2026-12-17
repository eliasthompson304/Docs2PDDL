"""Ask which types belong under others and recheck disputed answers."""

import json

from ..deterministic.hierarchy import validate_classification
from ..deterministic.schema import subtype_schema
from .models import ask


def ask_subtype(
    model, source, child: str, ancestor: str, descriptions: dict, *, feedback: str = ""
) -> str:
    """Ask an ordinary-language question, not a direct-parent question."""
    prompt = f"""SOURCE DOCUMENTATION:\n{source}
EXTRACTED TYPE DESCRIPTIONS:\n{json.dumps(descriptions, indent=2)}

Is a {child} a kind of {ancestor}?
Think of 'a kind of' as: every {child} is also a {ancestor}.
This is about type membership, NOT which type is the immediate parent.
Select YES only if supported by the source, NO only if the source rules
it out, or UNKNOWN if the source does not establish either answer.
Do not infer the reverse direction from a statement about the other direction.
{feedback}
Return ONLY JSON with the answer YES, NO, or UNKNOWN."""
    result = ask(model, prompt, subtype_schema())
    return validate_classification(result)


def ask_relationships(model, source, type_names, results):
    # STEP 2.1: natural-language type description.
    for type_name in type_names:
        print(f"=== 2.1 TYPE DESCRIPTION: {type_name} ===", flush=True)
        prompt = f"""SOURCE DOCUMENTATION:\n{source}
EXTRACTED TYPES: {", ".join(type_names)}
CURRENT TYPE: {type_name}

2.1 Based on the provided source documentation, what does {type_name}
represent? What characteristics distinguish it from other types in the domain?
Explain in plain English, and do not propose its parent in this answer."""
        results["type_descriptions"][type_name] = ask(model, prompt)

    # STEP 2.2: pairwise subtype questions (no parent selection by the model).
    pairwise = {}
    for child in type_names:
        for ancestor in type_names:
            if child == ancestor:
                continue  # Reflexivity is built into the type system.
            print(f"=== 2.2 IS {child} A KIND OF {ancestor}? ===", flush=True)
            pairwise[child, ancestor] = ask_subtype(
                model, source, child, ancestor, results["type_descriptions"]
            )
    return pairwise


def recheck_relationships(model, source, descriptions, pairwise, disputed, errors):
    changes = []
    for child, ancestor in sorted(disputed):
        print(f"=== RECHECK: IS {child} A KIND OF {ancestor}? ===", flush=True)
        feedback = (
            "The complete relationship table has the following structural issues:\n"
            + "\n".join(errors)
            + "\nReassess only this specific pair against the source. "
            "These graph errors do not tell us which answer is factually wrong. "
            "Do not change an answer merely to make the graph pass validation."
        )
        old = pairwise.get((child, ancestor), "UNKNOWN")
        new = ask_subtype(model, source, child, ancestor, descriptions, feedback=feedback)
        pairwise[child, ancestor] = new
        changes.append({"child": child, "ancestor": ancestor, "before": old, "after": new})
    return changes
