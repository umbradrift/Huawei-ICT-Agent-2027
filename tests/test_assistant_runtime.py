import io
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import Mock, patch
from urllib.error import HTTPError, URLError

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

    def test_v2_summary_rejects_nested_private_data(self):
        rt = Runtime("https://example.invalid","dummy")
        from src.assistant.runtime import check_summary
        check_summary(dict(self.payload,results=[dict(id=1,tool="network",status="ok",at="",fact="",file_count=0,
                                                metrics={"probe_ms":[1.2,3],"missing":["git"]})]))
        bad = [dict(hints=["local-id"]),dict(cards=[dict(self.payload["cards"][0],path="private")]),
               dict(manuals=[{"id":"x","token":"dummy"}]),
               dict(results=[dict(id=1,tool="health",status="ok",at="",fact="",file_count=0,
                                  metrics={"private":{"receipt":"local"}})])]
        with patch.object(Runtime,"_request") as send:
            for change in bad:
                with self.assertRaises(ValueError):
                    rt.measured("s",dict(self.payload,**change),1,"G")
            send.assert_not_called()

    def test_invalid_fields_and_endpoints(self):
        for address in ["http://example.invalid/runtimes/test/invocations", "https://example.invalid/other"]:
            with patch.dict(os.environ, {"AGENTARTS_RUNTIME_ENDPOINT":address, "AGENTARTS_RUNTIME_API_KEY":"sample"}):
                with self.assertRaises(ValueError):
                    Runtime.configured()
        with self.assertRaises(ValueError):
            envelope({**self.payload, "receipt":"private"})
        with self.assertRaises(ValueError):
            envelope({**self.payload, "results":[{"private":"local"}]})

    def test_probe_match_and_replay(self):
        rt = Runtime.checked("https://example.invalid/runtimes/demo/invocations?endpoint=dev", "sample")
        previous = []
        def receive(request, timeout):
            self.assertEqual(request.full_url, rt.base)
            payload = json.loads(request.data)
            self.assertEqual(set(payload), {"version", "probe"})
            self.assertRegex(payload["probe"], "^[0-9a-f]{32}$")
            self.assertNotEqual(request.get_header("X-hw-agentarts-session-id"), payload["probe"])
            previous.append(payload["probe"])
            return io.BytesIO(json.dumps({"version": 1, "echo": previous[0]}).encode())
        with patch("src.assistant.runtime.build_opener") as opener:
            opener.return_value.open = receive
            self.assertIn("回执匹配", rt.probe())
            with self.assertRaisesRegex(ValueError, "未收到匹配"):
                rt.probe()
        self.assertNotEqual(previous[0], previous[1])

    def test_gateway_diagnostics_redacted(self):
        rt = Runtime.checked("https://example.invalid/runtimes/demo/invocations", "sample")
        for code in (401,403,404,429,503):
            with self.subTest(code=code), patch("src.assistant.runtime.build_opener") as opener:
                opener.return_value.open.side_effect = HTTPError(rt.base, code, "private", {}, io.BytesIO())
                with self.assertRaisesRegex(ValueError, str(code)) as failure:
                    rt.probe()
                self.assertNotIn("private", str(failure.exception))
        with patch("src.assistant.runtime.build_opener") as opener:
            opener.return_value.open.side_effect = URLError("private")
            with self.assertRaisesRegex(ValueError, "连接失败"):
                rt.probe()
        for token in (" ", "Bearer example", "sample\r\nabc"):
            with self.assertRaises(ValueError):
                Runtime.checked(rt.base, token)

    def test_bad_responses(self):
        rt = Runtime.checked("https://example.invalid/runtimes/demo/invocations", "sample")
        for value in (b"private", b"x"*65537, b"[]", b'{"version":true,"decision":{}}',
                      b'{"version":1,"decision":null}', b'{"version":1,"error":"planner_unavailable"}'):
            with patch("src.assistant.runtime.build_opener") as opener:
                opener.return_value.open.return_value = io.BytesIO(value)
                with self.assertRaises(ValueError) as failure:
                    rt.invoke(self.task.s["id"],self.payload)
                self.assertNotIn("private", str(failure.exception))

    def test_sdk_in_process(self):
        try:
            __import__("agentarts.sdk")
        except ImportError as exc:
            if exc.name != "agentarts":
                raise
            self.skipTest("install requirements-agentarts.txt in an isolated environment")
        from starlette.testclient import TestClient
        with TestClient(create_app(self.model)) as client:
            self.assertEqual(client.get("/ping").json()["status"], "Healthy")
            rt = Runtime.checked("https://example.invalid/runtimes/demo/invocations", "sample")
            def route(request, timeout):
                return io.BytesIO(client.post("/invocations",content=request.data,
                    headers=dict(request.header_items())).content)
            with patch("src.assistant.runtime.build_opener") as opener:
                opener.return_value.open = route
                self.assertIn("回执匹配", rt.probe())
            for extra in ({"state":self.payload},{"probe":"bad"},{"version":True}):
                payload = {"version":1,"probe":"a"*32,**extra}
                self.assertIn("error",client.post("/invocations",json=payload).json())
            self.model.chat_text.assert_not_called()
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

    def test_custom_api_key_header_and_wrapped_response(self):
        with patch.dict(os.environ, {
            "AGENTARTS_RUNTIME_ENDPOINT": "https://example.invalid/runtimes/demo/invocations",
            "AGENTARTS_RUNTIME_API_KEY": "custom-secret-val",
            "AGENTARTS_RUNTIME_API_KEY_HEADER": "X-API-Key",
        }):
            rt = Runtime.configured()
        self.assertEqual(rt.header, "X-API-Key")

        def receive(request, timeout):
            self.assertEqual(request.get_header("X-api-key"), "custom-secret-val")
            self.assertIsNone(request.get_header("Authorization"))
            inner = decide(json.loads(request.data), self.model)
            return io.BytesIO(json.dumps({"output": inner}).encode())

        with patch("src.assistant.runtime.build_opener") as opener:
            opener.return_value.open = receive
            decision = rt.invoke(self.task.s["id"], self.payload)
            self.assertEqual(decision, self.expand)

        def receive_stringified(request, timeout):
            payload = json.loads(request.data)
            inner = json.dumps({"version": 1, "echo": payload["probe"]})
            return io.BytesIO(json.dumps({"result": inner}).encode())

        with patch("src.assistant.runtime.build_opener") as opener:
            opener.return_value.open = receive_stringified
            self.assertIn("回执匹配", rt.probe())

        for bad_header in ("Bad Header", "X:Inject", "a" * 65, "X\r\nY"):
            with self.assertRaises(ValueError):
                Runtime.checked("https://example.invalid/runtimes/demo/invocations", "sample", bad_header)
