"""Check the local endpoint and setup errors without loading model weights."""

import json
import unittest
from unittest.mock import patch

from utils.ollama import MODELS, chat


class OllamaTests(unittest.TestCase):
    @patch("utils.ollama.HTTPConnection")
    def test_requests_stay_on_loopback(self, connection):
        response = connection.return_value.getresponse.return_value
        response.status = 200
        response.read.return_value = b'{"done":true,"message":{"content":"{}"}}'
        schema = {"type": "object"}
        for model in MODELS:
            self.assertEqual(chat(model, "rules", "question", schema), "{}")
            connection.assert_called_with("127.0.0.1", 11434, timeout=300)
            method, path, data, headers = connection.return_value.request.call_args.args
            self.assertEqual((method, path), ("POST", "/api/chat"))
            self.assertEqual(json.loads(data)["model"], model)
            self.assertEqual(json.loads(data)["format"], schema)
            self.assertNotIn("Authorization", headers)

    @patch("utils.ollama.HTTPConnection")
    def test_unknown_model_rejected_before_connecting(self, connection):
        with self.assertRaises(ValueError):
            chat("unknown", "rules", "question")
        connection.assert_not_called()

    @patch("utils.ollama.HTTPConnection")
    def test_missing_model_names_pull_command(self, connection):
        connection.return_value.getresponse.return_value.status = 404
        with self.assertRaisesRegex(ValueError, "ollama pull gemma4:e4b"):
            chat("gemma4:e4b", "rules", "question")

    @patch("utils.ollama.HTTPConnection")
    def test_server_down(self, connection):
        connection.return_value.request.side_effect = ConnectionRefusedError
        with self.assertRaisesRegex(OSError, "ollama serve"):
            chat("gemma4:12b", "rules", "question")
