"""Make names safe for PDDL while retaining original labels and evidence."""

import hashlib
import re
from collections import Counter
from copy import deepcopy

from utils.action_contract import passage, validate_contract_bindings, validate_contract_structure


def identifiers(names):
    """Keep legal noncolliding labels; encode every other label injectively.

    Encoded namespace is reserved even if the source already uses that prefix.
    PDDL identifiers are case insensitive; maps preserve original spelling.
    """
    counts = Counter(n.lower() for n in names)
    reserved = {"and", "not", "or", "imply", "exists", "forall", "when", "either", "object"}
    return {
        n: n
        if re.fullmatch("[A-Za-z][A-Za-z0-9_-]*", n)
        and counts[n.lower()] == 1
        and not n.lower().startswith(("src-id-", "compiler-"))
        and n.lower() not in reserved
        else "src-id-" + n.encode().hex()
        for n in names
    }


def normalize_contract(contract, source=None):
    errors = validate_contract_structure(contract, source) + validate_contract_bindings(contract)
    if errors:
        raise ValueError("; ".join(dict.fromkeys(errors)))
    normalized = deepcopy(contract)
    maps = {
        key: identifiers([r["name"] for r in contract[key]])
        for key in ("types", "predicates", "parameters")
    }
    maps["actions"] = identifiers([contract["action"]])
    records = []
    for group, mapping in maps.items():
        for label, machine in mapping.items():
            if label != machine:
                records.append(
                    {
                        "kind": "identifier",
                        "namespace": group,
                        "source_label": label,
                        "machine": machine,
                    }
                )
    for t in normalized["types"]:
        t["name"] = maps["types"][t["name"]]
        if t["parent"] is not None:
            t["parent"] = maps["types"][t["parent"]]
    for p in normalized["predicates"]:
        p["name"] = maps["predicates"][p["name"]]
        p["types"] = [maps["types"][t] for t in p["types"]]
    for p in normalized["parameters"]:
        p["name"] = maps["parameters"][p["name"]]
        p["type"] = maps["types"][p["type"]]
    normalized["action"] = maps["actions"][contract["action"]]
    index_maps = {}
    for group in ("requires", "ensures"):
        unique = {}
        index_maps[group] = {}
        for i, c in enumerate(normalized[group]):
            a = c["atom"]
            a["predicate"] = maps["predicates"][a["predicate"]]
            a["arguments"] = ["?" + maps["parameters"][v[1:]] for v in a["arguments"]]
            key = (a["predicate"], *a["arguments"], c["truth"])
            index_maps[group][i] = list(unique).index(key) if key in unique else len(unique)
            if key in unique:
                # Retain every evidence item, even when the executable literal repeats.
                unique[key]["evidence"] += [
                    e for e in c["evidence"] if e not in unique[key]["evidence"]
                ]
                records.append({"kind": "duplicate", "section": group, "original_index": i})
            else:
                unique[key] = c
        normalized[group] = list(unique.values())
    for obligation in normalized["obligations"]:
        if "references" not in obligation:
            continue
        refs = []
        for ref in obligation["references"]:
            group, index = ref.split("/")
            replacement = f"{group}/{index_maps[group][int(index)]}" if group in index_maps else ref
            if replacement != ref:
                records.append({"kind": "reference", "original": ref, "normalized": replacement})
            if replacement not in refs:
                refs.append(replacement)
        obligation["references"] = refs
    evidence_store = {}
    if source is not None:
        for row in (
            contract["requires"]
            + contract["ensures"]
            + contract["obligations"]
            + contract.get("features", [])
            + contract.get("source_uncertainty", [])
        ):
            for q in row["evidence"]:
                start, end = passage(q, source)
                key = hashlib.sha256(source.encode()).hexdigest() + f":{start}:{end}"
                evidence_store[key] = {
                    "start": start,
                    "end": end,
                    "text": source[start:end],
                    "quote": q,
                }
    return {
        "original_contract": deepcopy(contract),
        "normalized_contract": normalized,
        "symbol_map": maps,
        "normalizations": records,
        "evidence_store": evidence_store,
        "evidence_references": {
            q: hashlib.sha256(source.encode()).hexdigest()
            + f":{passage(q, source)[0]}:{passage(q, source)[1]}"
            for row in contract["requires"]
            + contract["ensures"]
            + contract["obligations"]
            + contract.get("features", [])
            + contract.get("source_uncertainty", [])
            for q in row["evidence"]
        }
        if source is not None
        else {},
    }
