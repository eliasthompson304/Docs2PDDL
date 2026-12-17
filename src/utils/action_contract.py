"""Check action declarations, source references and variable bindings."""

import hashlib
import re
from copy import deepcopy

from utils.candidate_loader import build_candidate
from utils.contract_schema import CONTRACT_SCHEMA, LEGACY_SCHEMA, schema_errors


def validate_contract_structure(contract, source=None):
    errors = schema_errors(
        contract,
        CONTRACT_SCHEMA if isinstance(contract, dict) and "version" in contract else LEGACY_SCHEMA,
    )
    if errors:
        return errors
    for group in ("types", "predicates", "parameters"):
        names = [r["name"] for r in contract[group]]
        if any(not n or n.startswith("?") for n in names) or len(set(names)) != len(names):
            errors.append("Invalid or duplicate " + group)
    if not contract["action"]:
        errors.append("Empty action label")
    # Evidence is verified independently of source interpretation. Stable passage IDs
    # and offsets are materialized during normalization, leaving quotes untouched.
    rows = (
        contract["requires"]
        + contract["ensures"]
        + contract["obligations"]
        + contract.get("features", [])
        + contract.get("source_uncertainty", [])
    )
    for row in rows:
        if not row["evidence"] or any(not q.strip() for q in row["evidence"]):
            errors.append("Missing source evidence")
        elif source is not None:
            for q in row["evidence"]:
                if passage(q, source) is None:
                    errors.append("Ungrounded source evidence: " + q)
    if "version" in contract:
        for o in contract["obligations"]:
            allowed = {
                "context": {"nonoperative"},
                "permission": {"nonoperative"},
                "frame": {"frame"},
                "type_scope": {"types"},
                "execution": {"claims", "unsupported"},
            }
            if o["representation"] not in allowed[o["role"]]:
                errors.append("Invalid obligation representation: " + o["text"])
            for ref in o["references"]:
                bits = ref.split("/")
                if (
                    len(bits) != 2
                    or bits[0] not in ("requires", "ensures", "parameters", "types", "predicates")
                    or not bits[1].isdigit()
                    or int(bits[1]) >= len(contract[bits[0]])
                ):
                    errors.append("Invalid obligation reference: " + ref)
            if o["representation"] in ("types", "claims") and not o["references"]:
                errors.append("Missing formal obligation references")
            permitted = {
                "claims": {"requires", "ensures"},
                "types": {"types", "parameters", "predicates"},
            }
            if o["representation"] in permitted and any(
                ref.split("/")[0] not in permitted[o["representation"]] for ref in o["references"]
            ):
                errors.append("Obligation references do not match representation")
    return errors


def passage(quote, source):
    if quote.startswith("passage:"):
        parts = quote.split(":")
        if len(parts) != 4 or parts[1] != hashlib.sha256(source.encode()).hexdigest():
            return None
        try:
            start, end = int(parts[2]), int(parts[3])
        except ValueError:
            return None
        return (start, end) if 0 <= start < end <= len(source) else None
    # Presentation quotation wrappers are not part of an excerpt.
    q = quote.strip()
    if len(q) > 1 and q[0] in '"“' and q[-1] in '"”':
        q = q[1:-1]
    match = re.search(r"\s+".join(re.escape(w) for w in q.split()), source)
    return (match.start(), match.end()) if match else None


def raw_ontology(contract):
    return {
        "types": {t["name"]: deepcopy(t) for t in contract["types"]},
        "predicates": {
            p["name"]: {k: deepcopy(p[k]) for k in ("name", "types", "mutable")}
            for p in contract["predicates"]
        },
        "actions": {},
    }


def validate_contract_bindings(contract):
    errors = validate_contract_structure(contract)
    if errors:
        return errors
    data = raw_ontology(contract)
    data["actions"] = {
        contract["action"]: {
            "name": contract["action"],
            "parameters": {v["name"]: v["type"] for v in contract["parameters"]},
            "preconditions": [],
            "add_effects": [],
            "delete_effects": [],
        }
    }
    try:
        build_candidate(data)
    except (ValueError, TypeError) as exc:
        errors.append(str(exc))
    # Reuse candidate loader for inheritance, signatures, arity, variables and types.
    for group in ("requires", "ensures"):
        for c in contract[group]:
            atom = [c["atom"]["predicate"], *c["atom"]["arguments"]]
            data["actions"] = {
                contract["action"]: {
                    "name": contract["action"],
                    "parameters": {v["name"]: v["type"] for v in contract["parameters"]},
                    "preconditions": [atom],
                    "add_effects": [],
                    "delete_effects": [],
                }
            }
            try:
                ontology = build_candidate(data)
                if group == "ensures" and not ontology.predicates[atom[0]].mutable:
                    errors.append("Immutable effect: " + str(atom))
            except (ValueError, TypeError) as exc:
                errors.append(str(exc))
    data["actions"] = {}
    try:
        build_candidate(data)
    except (ValueError, TypeError) as exc:
        errors.append(str(exc))
    for group in ("requires", "ensures"):
        seen = {}
        for c in contract[group]:
            key = (c["atom"]["predicate"], *c["atom"]["arguments"])
            if key in seen and seen[key] != c["truth"]:
                errors.append("Contradictory " + group + ": " + str(key))
            seen[key] = c["truth"]
    return errors
