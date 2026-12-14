import io
import json
import os
import unittest
from types import SimpleNamespace
from unittest.mock import patch
from urllib.error import HTTPError, URLError

from src.assistant.builtin import build
from src.assistant.runtime import check_summary
from src.assistant.workflow import WorkflowEndpoint, tokyo_homestay


class AgentArtsWorkflowTests(unittest.TestCase):
    def test_checked_and_configured_validation(self):
        for bad_url in ("http://example.invalid/workflow", "https://user:pw@example.invalid/w", "https://example.invalid/w#frag"):
            with self.assertRaises(ValueError):
                WorkflowEndpoint.checked(bad_url, "sample-key")
        for bad_header in ("Bad Header", "X:Y", "a" * 65):
            with self.assertRaises(ValueError):
                WorkflowEndpoint.checked("https://example.invalid/w", "sample-key", header=bad_header)
        with self.assertRaises(ValueError):
            WorkflowEndpoint.checked("https://example.invalid/w", "sample-key", style="unknown")

        with patch.dict(os.environ, {
            "AGENTARTS_TOKYO_WORKFLOW_ENDPOINT": "https://example.invalid/workflows/tokyo/run",
            "AGENTARTS_TOKYO_WORKFLOW_API_KEY": "wf-key",
            "AGENTARTS_TOKYO_WORKFLOW_API_KEY_HEADER": "X-API-Key",
            "AGENTARTS_TOKYO_WORKFLOW_STYLE": "inputs",
        }):
            ep = WorkflowEndpoint.configured()
        self.assertEqual(ep.header, "X-API-Key")
        self.assertEqual(ep.style, "inputs")

    def test_invoke_styles_and_extractors(self):
        ep_direct = WorkflowEndpoint.checked("https://example.invalid/wf", "k1")
        def recv_direct(request, timeout):
            self.assertEqual(request.get_header("Authorization"), "Bearer k1")
            self.assertEqual(json.loads(request.data), {"query": "新宿附近适合四口之家的民宿"})
            return io.BytesIO(json.dumps({"result": "推荐新宿西口家庭民宿，近地铁站。"}).encode())

        with patch("src.assistant.workflow.build_opener") as opener:
            opener.return_value.open = recv_direct
            self.assertIn("新宿西口", ep_direct.invoke("新宿附近适合四口之家的民宿"))

        ep_inputs = WorkflowEndpoint.checked("https://example.invalid/wf", "k2", header="X-API-Key", style="inputs")
        def recv_inputs(request, timeout):
            self.assertEqual(request.get_header("X-api-key"), "k2")
            self.assertEqual(json.loads(request.data), {"inputs": {"query": "樱花季房东怎么定价？"}})
            return io.BytesIO(json.dumps({"outputs": {"result": "建议在旺季上调 25%–35%。"}}).encode())

        with patch("src.assistant.workflow.build_opener") as opener:
            opener.return_value.open = recv_inputs
            self.assertIn("25%–35%", ep_inputs.invoke("樱花季房东怎么定价？"))

    def test_errors_redacted_and_limits(self):
        ep = WorkflowEndpoint.checked("https://example.invalid/wf", "k1")
        with self.assertRaises(ValueError):
            ep.invoke("   ")
        with self.assertRaises(ValueError):
            ep.invoke("a" * 2001)
        for code in (401, 403, 404, 429, 502):
            with self.subTest(code=code), patch("src.assistant.workflow.build_opener") as opener:
                opener.return_value.open.side_effect = HTTPError(ep.url, code, "secret-msg", {}, io.BytesIO())
                with self.assertRaisesRegex(ValueError, str(code)) as err:
                    ep.invoke("入住时间")
                self.assertNotIn("secret-msg", str(err.exception))
        with patch("src.assistant.workflow.build_opener") as opener:
            opener.return_value.open.side_effect = URLError("secret-host")
            with self.assertRaisesRegex(ValueError, "连接 AgentArts 工作流失败"):
                ep.invoke("入住时间")
        for bad_body in (b"not-json", b"x" * 65537, b"{}"):
            with patch("src.assistant.workflow.build_opener") as opener:
                opener.return_value.open.return_value = io.BytesIO(bad_body)
                with self.assertRaises(ValueError):
                    ep.invoke("入住时间")

    def test_catalog_registration_and_summary_compatibility(self):
        catalog = build()
        self.assertIn("tokyo_homestay", catalog.tools)
        tool = catalog.tools["tokyo_homestay"]
        self.assertEqual(tool.group, "work")
        self.assertEqual(tool.mode, "network")
        self.assertEqual(list(tool.args), ["query"])

        with patch.dict(os.environ, {
            "AGENTARTS_TOKYO_WORKFLOW_ENDPOINT": "https://example.invalid/wf",
            "AGENTARTS_TOKYO_WORKFLOW_API_KEY": "k1",
        }), patch("src.assistant.workflow.build_opener") as opener:
            opener.return_value.open.return_value = io.BytesIO(json.dumps({"data": {"answer": "浅草寺附近交通便利。"}}).encode())
            out = tokyo_homestay(SimpleNamespace(task_id="a" * 32), "推荐浅草民宿")
        self.assertEqual(out.status, "ok")
        self.assertIn("浅草寺", out.fact)
        # Verify metrics satisfy v2 check_summary strict typing (no string metrics).
        state = dict(
            goal="查东京民宿", notes=[], hints=[], denied=[], error="", query="", group="", page=0,
            groups={"work": "办公"}, cards=[], more=False, manuals=[],
            results=[dict(id=1, tool="tokyo_homestay", status=out.status, fact=out.fact,
                          metrics=out.metrics, at="2026-12-14T00:00:00Z", file_count=0)],
        )
        check_summary(state)


if __name__ == "__main__":
    unittest.main()
