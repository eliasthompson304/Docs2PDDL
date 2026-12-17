"""Build and validate a type tree from pairwise comparisons."""


def analyze_subtypes(
    pairwise: dict, type_names
) -> tuple[dict | None, list[str], set[tuple[str, str]]]:
    """Build a single-parent hierarchy from supported YES relationships.

    UNKNOWN is legitimate missing evidence, not a validation error. Compute
    transitive closure of YES edges; reject cycles, NO/closure contradictions,
    and incomparable multiple immediate parents. Structural validity does not
    establish that a YES classification is supported by the source.
    """
    errors, disputed = [], set()
    positive = {(a, b) for (a, b), v in pairwise.items() if v == "YES"}

    # Missing API results are different from explicit UNKNOWN judgments.
    for child in type_names:
        for ancestor in type_names:
            if child != ancestor and (child, ancestor) not in pairwise:
                errors.append(f"Missing comparison: {child} is a {ancestor}")
                disputed.add((child, ancestor))

    # Reachability represents all supported AND transitively implied ancestors.
    reachable = {t: set() for t in type_names}
    for child, ancestor in positive:
        reachable[child].add(ancestor)
    for intermediate in type_names:
        for child in type_names:
            if intermediate in reachable[child]:
                reachable[child].update(reachable[intermediate])

    # A positive cycle includes self-reachability; no arbitrary edge deletion.
    for child in type_names:
        if child in reachable[child]:
            errors.append(f"Positive subtype cycle involving {child}")
            disputed.update(
                (a, b)
                for a, b in positive
                if a == child or b == child or (a in reachable[child] and child in reachable[a])
            )

    # A NO contradicting a transitive implication must be reviewed.
    for child in type_names:
        for ancestor in reachable[child]:
            if child != ancestor and pairwise.get((child, ancestor)) == "NO":
                errors.append(
                    f"Transitivity conflict: {child} is a {ancestor} is implied, but classified NO"
                )
                disputed.add((child, ancestor))
                disputed.update((a, b) for a, b in positive if a == child or b == ancestor)

    if errors:
        return None, list(dict.fromkeys(errors)), disputed

    parents = {}
    for child in type_names:
        ancestors = reachable[child]
        # Immediate ancestors are the closest ones in the transitive closure.
        immediate = {
            b for b in ancestors if not any(b in reachable[c] for c in ancestors if c != b)
        }
        if len(immediate) > 1:
            errors.append(
                f"Multiple incomparable immediate parents for {child}: {sorted(immediate)}"
            )
            disputed.update((child, b) for b in immediate)
        else:
            parents[child] = next(iter(immediate)) if immediate else None
    return (parents if not errors else None), errors, disputed


def validate_parents(parents: dict, type_names) -> list[str]:
    """Independent final structural check of the derived parent mapping."""
    errors = []
    for t in type_names:
        if t not in parents:
            errors.append(f"Missing type: {t}")
        elif parents[t] == t:
            errors.append(f"Self-parent: {t}")
        elif parents[t] is not None and parents[t] not in type_names:
            errors.append(f"Unknown parent: {t} -> {parents[t]}")
    for t in type_names:
        seen = set()
        cur = t
        while cur is not None and cur in parents:
            if cur in seen:
                errors.append(f"Cycle involving {cur}")
                break
            seen.add(cur)
            cur = parents[cur]
    return list(dict.fromkeys(errors))


def validate_classification(result):
    if set(result) != {"answer"} or result["answer"] not in {"YES", "NO", "UNKNOWN"}:
        raise ValueError("Invalid pairwise classification")
    return result["answer"]
