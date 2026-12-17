"""Keep model dependencies out of the rules used to check model replies."""

import subprocess
import sys
import unittest
from pathlib import Path


class LayerTests(unittest.TestCase):
    def test_rules_import_without_model_code(self):
        # Start a clean interpreter without site-packages or inherited Python paths.
        src = Path(__file__).resolve().parents[1] / "src"
        check = """
import sys
from importlib import import_module
from pathlib import Path

for pipeline in ("pipeline_a", "pipeline_b"):
    for path in Path(pipeline, "deterministic").glob("*.py"):
        import_module(f"{pipeline}.deterministic.{path.stem}")

for name in sys.modules:
    if "probabilistic" in name.split("."):
        raise ImportError(f"Rules loaded model code from {name}")
"""
        subprocess.run([sys.executable, "-B", "-E", "-S", "-c", check], cwd=src, check=True)
