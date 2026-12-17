"""Read model replies and verify that punctuation repairs preserve every value."""

import json
import re

JSON_TOKEN = re.compile(r'"(?:\\.|[^"\\])*"|[{}\[\]:]|[^\s,{}\[\]:"]+|[^\s,]')


def decode(raw):
    raw = raw.strip()
    if raw.startswith(("```json\n", "```\n")) and raw.endswith("```"):
        raw = raw.split("\n", 1)[1][:-3].strip()
    return raw


def parse_repair(original, fixed):
    if JSON_TOKEN.findall(original) != JSON_TOKEN.findall(fixed):
        raise ValueError("Formatter changed protected tokens")
    return json.loads(fixed)
