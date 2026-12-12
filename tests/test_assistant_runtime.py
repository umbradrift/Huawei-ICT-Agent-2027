import io
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import Mock, patch

from src.assistant.catalog import Catalog, Tool
from src.assistant.runtime import Runtime, create_app, decide, envelope
from src.assistant.tasks import Session, Journal


class AgentArtsTransport(unittest.TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        c = Catalog()
        c.add(Tool("health", "system", "系统健康", "系统", "read", "none", "摘要"), Mock())
        self.task = Session.create(Journal(Path(folder.name)/"tasks.sqlite3"), c, "系统检查")
        self.payload = self.task.payload()
        self.model = Mock()
        self.expand = {"action": "expand", "ids": ["health"]}
        self.model.chat_text.return_value = json.dumps(self.expand)

    def test_request_and_revalidation(self):
        with patch.dict(os.environ, {"AGENTARTS_RUNTIME_ENDPOINT":"https://example.invalid/runtimes/demo/invocations",
                                     "AGENTARTS_RUNTIME_API_KEY":"sample-no-secret"}):
            rt = Runtime.configured()
        def receive(request, timeout):
            self.assertEqual(request.get_header("Authorization"), "Bearer sample-no-secret")
            self.assertEqual(request.get_header("X-hw-agentarts-session-id"), self.task.s["id"])
            return io.BytesIO(json.dumps(decide(json.loads(request.data), self.model)).encode())
        with patch("src.assistant.runtime.build_opener") as opener:
            opener.return_value.open = receive
            self.task.decide(rt.invoke(self.task.s["id"], self.payload))
            self.assertEqual(self.task.s["expanded"], ["health"])
            self.model.chat_text.return_value = '{"action":"run"}'
            with self.assertRaises(ValueError):
                self.task.decide(rt.invoke(self.task.s["id"], self.payload))
            self.assertEqual(self.task.s["state"], "ready")

    def test_invalid_fields_and_endpoints(self):
        for address in ["http://example.invalid/runtimes/test/invocations", "https://example.invalid/other"]:
            with patch.dict(os.environ, {"AGENTARTS_RUNTIME_ENDPOINT":address, "AGENTARTS_RUNTIME_API_KEY":"sample"}):
                with self.assertRaises(ValueError):
                    Runtime.configured()
        with self.assertRaises(ValueError):
            envelope({**self.payload, "receipt":"private"})
        with self.assertRaises(ValueError):
            envelope({**self.payload, "results":[{"private":"local"}]})

    def test_sdk_in_process(self):
        try:
            __import__("agentarts.sdk")
        except ImportError as exc:
            if exc.name != "agentarts":
                raise
            self.skipTest("install requirements-agentarts.txt in an isolated environment")
        from starlette.testclient import TestClient
        with TestClient(create_app(self.model)) as client:
            response = client.post("/invocations", json=envelope(self.payload),
                                   headers={"X-Hw-Agentarts-Session-Id":self.task.s["id"]})
            self.assertEqual(response.status_code, 200)
            self.assertEqual(response.json()["decision"], self.expand)
            self.task.decide(response.json()["decision"])
            self.assertEqual(self.task.s["expanded"], ["health"])
            self.model.chat_text.assert_called_once()
            self.model.chat_text.side_effect = RuntimeError("private")
            response = client.post("/invocations", json=envelope(self.payload))
            self.assertNotIn("private", response.text)
            self.assertEqual(response.json()["error"], "planner_unavailable")
