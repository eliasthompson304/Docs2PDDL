"""Paths and file formats shared by the command-line tools."""

import json
from pathlib import Path

SRC = Path(__file__).resolve().parents[1]
EXAMPLES = SRC.parent / "examples"


def write_json(path, value):
    path.write_text(json.dumps(value, indent=2) + "\n", encoding="utf-8")
