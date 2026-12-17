"""Offline checks. Only model replies are simulated."""

import json
import unittest
from contextlib import ExitStack
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

import execute
import generate
from pipeline_a.probabilistic import actions, discovery, proposals, results, subtypes
from pipeline_b.probabilistic import extract
from pipeline_b.probabilistic.local import local
from utils.planning import read_domain, solve


def fact(label, truth=True):
    return {"fact": label, "arguments": ["x"], "truth": truth, "source": "P01"}


def decisions():
    return {
        "types": [{"name": "Lamp", "parent": "", "source": "P01"}],
        "actions": [
            {
                "name": "Switch",
                "source": "P01",
                "outcome": "deterministic",
                "roles": [{"name": "x", "type": "Lamp", "source": "P01"}],
                "before": [fact("off")],
                "after": [fact("on"), fact("off", False)],
            }
        ],
    }


def task():
    return dict(
        objects={"a": "Lamp"},
        initial=[["off", "a"]],
        goal=[["on", "a"]],
        negative_goal=[],
        initial_state_semantics="closed_world",
    )


class Workflow(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.folder = Path(temp.name)
        self.source = self.folder / "lamp.txt"
        self.source.write_text("Switch turns a lamp from off to on.")
        self.output = self.folder / "out"

    def run_a(self, replies):
        with ExitStack() as patches:
            ask = patches.enter_context(patch.object(discovery, "ask", side_effect=replies))
            for module in (actions, proposals, results, subtypes):
                patches.enter_context(patch.object(module, "ask", ask))
            code = generate.main(
                ["a", "--source", str(self.source), "--output", str(self.folder / "a.json")]
            )
        self.assertTrue(all(call.args[0] == "gemma4:12b" for call in ask.call_args_list))
        return code, json.loads((self.folder / "a.json").read_text())

    def run_b(self, answer):
        with patch.object(extract, "local", return_value=answer) as local_call:
            generate.main(
                ["b", "--model", "gemma4:e4b", str(self.source), "--output", str(self.output)]
            )
        self.assertEqual(local_call.call_args.args[0], "gemma4:e4b")
        return json.loads((self.output / "lamp.json").read_text())

    def test_staged_missing_parameter_and_export(self):
        code, report = self.run_a(
            [
                {"types": ["Lamp"], "actions": ["Switch"]},
                "Lamp",
                "purpose",
                "effects",
                "review",
                "review",
                {"answer": "NO"},
                {
                    "parameters": {},
                    "preconditions": [["off", "x"]],
                    "add_effects": [["on", "x"]],
                    "delete_effects": [["off", "x"]],
                },
                {"types": {"x": "Lamp"}},
            ]
        )
        self.assertEqual(code, 0)
        self.assertEqual(report["status"], "completed")
        domain = read_domain(self.folder / "a.pddl")
        result = solve(*domain, task(), self.folder)
        self.assertEqual(result["plan"], ["(switch a)"])
        self.assertTrue(result["replay"]["verified"])

    def test_cycle_stops_before_actions(self):
        code, report = self.run_a(
            [{"types": ["A", "B"], "actions": ["Switch"]}, "A", "B"] + [{"answer": "YES"}] * 4
        )
        self.assertEqual(code, 1)
        self.assertEqual(report["status"], "blocked_no_progress")
        self.assertEqual(report["actions"], {})
        self.assertFalse((self.folder / "a.pddl").exists())

    def test_source_first_and_request(self):
        report = self.run_b(decisions())
        self.assertEqual(len(report["evidence_links"]), 6)
        self.assertTrue(
            json.loads((self.output / "manifest.json").read_text())["pipeline_unchanged"]
        )
        reply = dict(
            objects=[{"id": "a", "type": "Lamp"}],
            initial=[{"predicate": "off", "arguments": ["a"]}],
            goal=[{"predicate": "on", "arguments": ["a"]}],
            negative_goal=[],
            questions=[],
            assumptions=[],
            initial_state_semantics="closed_world",
        )
        with patch("utils.interpret.chat", return_value=json.dumps(reply)) as create:
            code = execute.main(
                [
                    str(self.output / "lamp.pddl"),
                    str(self.source),
                    "Turn on lamp a.",
                    "--output",
                    str(self.folder / "plan"),
                ]
            )
            self.assertEqual(
                json.loads(create.call_args.args[2])["source"], self.source.read_text()
            )
        self.assertEqual(code, 0)
        plan = json.loads((self.folder / "plan/report.json").read_text())
        self.assertEqual(plan["plan"], ["(switch a)"])
        self.assertTrue(plan["replay"]["verified"])

    def test_standalone_domain_and_unreachable_goal(self):
        self.run_b(decisions())
        path = self.folder / "standalone.pddl"
        path.write_text((self.output / "lamp.pddl").read_text())
        domain = read_domain(path)
        request = task()
        request["objects"]["a"] = "lamp"
        self.assertEqual(solve(*domain, request, self.folder)["plan"], ["(switch a)"])
        request["initial"] = []
        self.assertEqual(solve(*domain, request, self.folder)["status"], "no-plan")

    def test_unsupported_branch_keeps_json(self):
        answer = decisions()
        answer["actions"][0]["outcome"] = "branch"
        self.assertIn("contracts", self.run_b(answer))
        admission = json.loads((self.output / "lamp.admission.json").read_text())
        self.assertFalse(admission["supported"])
        self.assertFalse((self.output / "lamp.pddl").exists())

    def test_bad_evidence_is_recorded(self):
        answer = decisions()
        answer["actions"][0]["source"] = "P99"
        self.assertIn("outside enum", self.run_b(answer)["extraction_error"])

    def test_formatter_cannot_change_values(self):
        with patch("utils.ollama.HTTPConnection") as connection:
            response = connection.return_value.getresponse.return_value
            response.status = 200
            response.read.side_effect = [
                json.dumps({"done": True, "message": {"content": text}})
                for text in ('{"x":1,}', '{"x":2}')
            ]
            calls = []
            with self.assertRaisesRegex(ValueError, "Syntax remains unresolved"):
                local("gemma4:e4b", "prompt", {}, "system", calls)
            self.assertFalse(calls[-1]["accepted"])
            self.assertEqual(len(calls), 2)
            for request in connection.return_value.request.call_args_list:
                self.assertEqual(json.loads(request.args[2])["model"], "gemma4:e4b")
            for entry in calls:
                self.assertEqual(entry["provider"], "ollama")
                self.assertEqual(entry["model"], "gemma4:e4b")

    def test_negative_goal_uses_companion_without_changing_input(self):
        self.run_b(decisions())
        path = self.output / "lamp.pddl"
        original = path.read_bytes()
        request = task()
        request.update(goal=[], negative_goal=[["off", "a"]])
        result = solve(*read_domain(path), request, self.folder)
        self.assertTrue(result["replay"]["verified"])
        self.assertEqual(result["plan"], ["(switch a)"])
        self.assertEqual(original, path.read_bytes())

    def test_clarification_does_not_run_planner(self):
        self.run_b(decisions())
        with patch("utils.interpret.chat", return_value=json.dumps({"questions": ["Which lamp?"]})):
            folder = self.folder / "unclear"
            code = execute.main(
                [
                    str(self.output / "lamp.pddl"),
                    str(self.source),
                    "Turn it on",
                    "--output",
                    str(folder),
                ]
            )
        self.assertEqual(code, 1)
        self.assertEqual(
            json.loads((folder / "report.json").read_text())["status"], "clarification_needed"
        )
        self.assertFalse((folder / "problem.pddl").exists())
