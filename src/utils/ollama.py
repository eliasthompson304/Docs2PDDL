"""Talk directly to the local Ollama server for all Gemma requests."""

import json
from http.client import HTTPConnection, HTTPException

MODELS = ("gemma4:12b", "gemma4:e4b")
DEFAULT_MODEL = MODELS[0]


def add_model_option(parser):
    parser.add_argument(
        "--model",
        choices=MODELS,
        default=DEFAULT_MODEL,
        help="Local Ollama model (default: %(default)s)",
    )


def chat(
    model, system, prompt, schema=None, *, context=8192, max_output=None, timeout=300, log=None
):
    """Return the assistant's text. Reject missing, empty and truncated responses."""
    if model not in MODELS:
        raise ValueError(f"Unsupported local model: {model}")
    options = {"temperature": 0, "num_ctx": context}
    if max_output is not None:
        options["num_predict"] = max_output
    body = {
        "model": model,
        "stream": False,
        "think": False,
        "options": options,
        "messages": [{"role": "system", "content": system}, {"role": "user", "content": prompt}],
    }
    if schema is not None:
        body["format"] = schema
    server = HTTPConnection("127.0.0.1", 11434, timeout=timeout)
    try:
        server.request(
            "POST", "/api/chat", json.dumps(body).encode(), {"Content-Type": "application/json"}
        )
        response = server.getresponse()
        if response.status == 404:
            raise ValueError(f"Model {model} unavailable. Run: ollama pull {model}")
        packet = json.load(response)
        if response.status != 200 or "error" in packet:
            raise ValueError(f"Ollama error: {packet.get('error', response.status)}")
    except TimeoutError as exc:
        raise OSError(f"Ollama timed out after {timeout} seconds using {model}") from exc
    except (OSError, HTTPException) as exc:
        raise OSError(
            "Cannot reach local Ollama. Start the Ollama app or run 'ollama serve'."
        ) from exc
    finally:
        server.close()
    raw = packet.get("message", {}).get("content", "")
    if log is not None:
        log.update(
            raw=raw,
            input_tokens=packet.get("prompt_eval_count"),
            output_tokens=packet.get("eval_count"),
            done_reason=packet.get("done_reason"),
        )
    if not packet.get("done") or packet.get("done_reason") == "length":
        raise ValueError("Ollama response was incomplete or truncated")
    if not isinstance(raw, str) or not raw.strip():
        raise ValueError("Ollama returned an empty response")
    return raw
