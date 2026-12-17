"""Ask Ollama for decisions and allow punctuation-only repair of malformed JSON."""

import json
from time import perf_counter

from utils.ollama import chat

from ..deterministic.parsing import decode, parse_repair
from .formatting import format_json


def local(model, prompt, schema, system, calls, *, context=4096, max_output=2000, timeout=150):
    call = {"provider": "ollama", "model": model, "prompt": prompt, "schema": schema}
    calls.append(call)
    start = perf_counter()
    try:
        raw = chat(
            model,
            system + " Return JSON only.",
            prompt + "\nJSON schema: " + json.dumps(schema, separators=(",", ":")),
            schema,
            context=context,
            max_output=max_output,
            timeout=timeout,
            log=call,
        )
    finally:
        call["seconds"] = perf_counter() - start
    original = decode(raw)
    try:
        return json.loads(original)
    except json.JSONDecodeError as exc:
        formatting = {
            "provider": "ollama",
            "model": model,
            "role": "syntax_only",
            "input": original,
            "trigger": str(exc),
        }
        calls.append(formatting)
        start = perf_counter()
        try:
            fixed = decode(format_json(model, original))
            formatting["raw"] = fixed
            value = parse_repair(original, fixed)
            formatting["accepted"] = True
            return value
        except (OSError, ValueError) as error:
            formatting.update(accepted=False, error=str(error))
            raise ValueError("Syntax remains unresolved after local repair") from error
        finally:
            formatting["seconds"] = perf_counter() - start
