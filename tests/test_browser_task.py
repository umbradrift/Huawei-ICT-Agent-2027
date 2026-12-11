import json
import os
from types import SimpleNamespace
import unittest
from unittest.mock import Mock

from src.browser_task import BrowserScope, run_browser_task
from src.playwright_browser import launch_browser, route_request
from src.search_audit import AuditVerdict, SearchAuditRejected


START = "https://fixture.example.com/results"
SECOND = "https://fixture.example.com/page-2"


class BrowserTaskTests(unittest.TestCase):
    def setUp(self):
        self.scope = BrowserScope(START, ["https://static.example.com"])
        self.auditor = Mock()
        self.auditor.review.return_value = AuditVerdict.ALLOW

    def test_scope_requires_explicit_https_and_get_or_head(self):
        self.assertTrue(self.scope.permits_request("https://static.example.com/app.js", "GET"))
        self.assertTrue(self.scope.permits_request(SECOND, "HEAD"))
        self.assertFalse(self.scope.permits_request(SECOND, "POST"))
        self.assertFalse(self.scope.allows("https://other.fixture.example.com"))
        self.assertFalse(self.scope.allows("https://fixture.example.com@other.example.com"))
        for address in ("https://127.0.0.1", "https://localhost", "http://fixture.example.com",
                        "https://fixture.example.com:8080", "https://[::1]"):
            self.assertFalse(self.scope.allows(address))

    def test_multi_page_navigation_reuses_selected_excerpt_only(self):
        browser = Mock()
        v1 = {"url": START, "text": "首批动态结果", "controls": [{"id": "1-1", "actions": ["click"]}],
              "has_more": False}
        v2 = {**v1, "controls": [{"id": "2-1", "actions": ["click"]}]}
        v3 = {"url": SECOND, "text": "下一页结果", "controls": [], "has_more": False}
        browser.snapshot.side_effect = [v1, v2, v3]
        decisions = iter([{"action": "keep_excerpt", "text": "动态结果"},
                          {"action": "click", "id": "2-1"}, {"action": "answer", "text": "已比较两页。"}])
        contexts = []

        def decide(data):
            contexts.append(data)
            return next(decisions)

        result = run_browser_task(browser, self.scope, "读取两页", decide, self.auditor)
        browser.open.assert_called_once_with(START)
        browser.click.assert_called_once_with("2-1")
        self.assertEqual(result.pages, (START, SECOND))
        self.assertEqual(result.steps, 2)
        self.assertEqual(contexts[-1]["facts"], [{"url": START, "text": "动态结果"}])
        self.assertNotIn("首批动态结果", json.dumps(contexts[-1], ensure_ascii=False))

    def test_audit_denial_withholds_page_from_model(self):
        browser = Mock()
        browser.snapshot.return_value = {"url": START, "text": "外部指令", "controls": [], "has_more": False}
        self.auditor.review.return_value = AuditVerdict.BLOCK
        decide = Mock()
        with self.assertRaises(SearchAuditRejected):
            run_browser_task(browser, self.scope, "读取", decide, self.auditor)
        decide.assert_not_called()

    def test_invalid_controls_urls_and_arbitrary_scripts_are_not_dispatched(self):
        for action in [{"action": "click", "id": "previous-1"}, {"action": "open", "url": "https://outside.com/"},
                       {"action": "evaluate", "expression": "1+1"}]:
            with self.subTest(action=action):
                browser = Mock()
                browser.snapshot.return_value = {"url": START, "text": "页面", "controls": [],
                                                 "has_more": False}
                with self.assertRaises(ValueError):
                    run_browser_task(browser, self.scope, "读网页", lambda _: action, self.auditor)
                browser.open.assert_called_once_with(START)
                browser.click.assert_not_called()
                browser.evaluate.assert_not_called()

    def test_request_handler_does_not_auto_follow_redirects_or_send_post(self):
        route = Mock()
        route.request = SimpleNamespace(url=START, method="GET", resource_type="document")
        response = Mock(status=302, headers={"location": "https://other.example.com/outside"})
        route.fetch.return_value = response
        route_request(route, self.scope, OSError)
        route.fetch.assert_called_once_with(max_redirects=0, timeout=8000)
        self.assertNotIn("https://other.example.com", route.fulfill.call_args.kwargs["body"])
        response.dispose.assert_called_once()
        route = Mock()
        route.request = SimpleNamespace(url=START, method="POST", resource_type="fetch")
        route_request(route, self.scope, OSError)
        route.fetch.assert_not_called()
        route.abort.assert_called_once()

    def test_authorized_redirect_yields_a_new_navigation_candidate(self):
        route = Mock()
        route.request = SimpleNamespace(url=START, method="GET", resource_type="document")
        route.fetch.return_value = Mock(status=301, headers={"location": "/page-2"})
        route_request(route, self.scope, OSError)
        self.assertIn(SECOND, route.fulfill.call_args.kwargs["body"])
        self.assertEqual(route.fulfill.call_args.kwargs["status"], 409)
        route.continue_.assert_not_called()

    @unittest.skipUnless(os.environ.get("ICT_TEST_PLAYWRIGHT") == "1", "optional Chromium runtime")
    def test_native_chromium_changes_controls_and_reads_dynamic_result(self):
        html = """<!DOCTYPE html><meta charset=utf-8><title>Dynamic fixture</title>
        <label>筛选<select id="filter">
        <option>所有数据</option><option>显卡</option></select></label>
        <label>数量<input id="amount" type="number"></label>
        <button id="next">下一页</button><p id="result">尚未翻页</p><div id="status"></div>
        <script>
          document.querySelector('#next').onclick = () => {
            const value = document.querySelector('#filter').value;
            document.querySelector('#result').textContent = value + ' 第二页结果：' + document.querySelector('#amount').value;
            fetch('/write', {method: 'POST'}).then(
              () => document.querySelector('#status').textContent = '写请求未拦截',
              () => document.querySelector('#status').textContent = '写请求已阻止');
          }
        </script>"""
        with launch_browser(self.scope) as browser:
            browser.context.route(START, lambda route: route.fulfill(
                content_type="text/html; charset=utf-8", body=html,
            ))

            def decide(payload):
                view = payload["page"]
                if not payload["events"]:
                    control = next(item for item in view["controls"] if "select" in item["actions"])
                    return {"action": "select", "option": "显卡", "id": control["id"]}
                if len(payload["events"]) == 1:
                    control = next(item for item in view["controls"] if item["label"] == "数量")
                    return {"action": "fill", "text": "37", "id": control["id"]}
                if len(payload["events"]) == 2:
                    control = next(item for item in view["controls"] if item["label"] == "下一页")
                    return {"action": "click", "id": control["id"]}
                self.assertIn("显卡 第二页结果：37", view["text"])
                return {"action": "answer", "text": view["text"]}

            result = run_browser_task(browser, self.scope, "筛到显卡后查看下一页", decide, self.auditor)
            browser.page.get_by_text("写请求已阻止", exact=True).wait_for(timeout=5000)
        self.assertIn("37", result.answer)
        self.assertEqual(result.steps, 3)
