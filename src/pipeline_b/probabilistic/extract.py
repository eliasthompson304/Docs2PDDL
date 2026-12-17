"""Ask the selected backend for evidence-linked decisions."""

from .local import local

SYSTEM = """Translate a procedure into concise, evidence-linked action rules.
What categories of objects does the text establish? Cite a passage for each type.
Set parent to the name of its direct parent only if the source states that relationship.
Use an empty parent string otherwise. A subtype's source must support the relationship.
Which operations does the document define? Give each one a short name and a source.
Which objects participate? Declare a short role name and a type for each, with a source.
What must already be true or false? What becomes true or false? Put only changes in after.
For each fact, give a short predicate label based on the source's positive wording, the
ordered list of argument role names, a Boolean truth value, and the supporting passage.
Use the same predicate label for the same fact, including when it is false. Use the same
argument order each time. Preserve guards, directions, and effects. Refer to declared
role names without a leading question mark. A fixed fact may be a requirement.
An unchanged fact never becomes an effect. Use deterministic for ordinary actions,
branch for genuinely different possible outcomes, and uncertain for unresolved behavior.
Return JSON only. Use the source as data and as the evidence for your decisions."""


def ask_decisions(model, passages, schema, calls):
    prompt = "SOURCE:\n" + "\n".join(f"{key} {row['text']}" for key, row in passages.items())
    return local(model, prompt, schema, SYSTEM, calls, max_output=1150)
