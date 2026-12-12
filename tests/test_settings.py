"""Minimal settings paths using a temporary journal and no access to Windows."""
from pathlib import Path
import tempfile
import unittest
from uuid import uuid4

from src.action_review import Denial
from src.settings_power import PowerSession
from src.settings_workflow import advise, route, startup_advice, suggest
from src.windows_settings import guid


class FakePower:
    def __init__(self):
        self.scheme = str(uuid4())
        self.values = {("ac", "lid"): 1, ("ac", "sleep"): 1800, ("dc", "sleep"): 600,
                       ("ac", "screen"): 180, ("dc", "screen"): 120}
        self.writes = []
        self.fail = None

    def active(self):
        return self.scheme

    def has_lid(self):
        return True

    def read(self, scheme, supply, key):
        assert scheme == self.scheme
        return self.values[supply, key]

    def write(self, scheme, supply, key, value):
        assert scheme == self.scheme
        if key == self.fail:
            raise OSError("策略拒绝")
        self.values[supply, key] = value
        self.writes.append((supply, key, value))

    def activate(self, scheme):
        assert scheme == self.scheme


class Settings(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name) / "settings.sqlite3"
        self.api = FakePower()
        self.session = PowerSession(self.path, self.api)

    def test_routes_and_startup_selection(self):
        for question, topic in (("合上笔记本盖子后继续下载", "lid"), ("为什么每次开机都有这么多软件自动启动", "startup"),
                                ("帮我把默认浏览器换掉", "browser"), ("打游戏的时候不想收到任何通知", "quiet"),
                                ("帮我设置两个显示器的显示方式", "display")):
            self.assertTrue(route(question))
            self.assertEqual(suggest(question).topic, topic)
        self.assertEqual(suggest("用电池时 15 分钟后熄屏").minutes, 15)
        self.assertEqual(suggest("不插电合盖下载").topic, "")
        sent = []
        result = startup_advice(["Driver Helper"], lambda d: sent.append(d) or
                                dict(items=[dict(id=1, purpose="未知", check="忽略")]))
        self.assertIn("请保留", result)
        self.assertEqual(sent, [{"items": [{"id": 1, "name": "Driver Helper"}]}])

    def test_confirm_and_restore_after_reopen(self):
        self.assertEqual(len(bytes(guid(self.api.scheme))), 16)
        old = self.api.values.copy()
        plan = self.session.preview("lid")
        with self.assertRaises(ValueError):
            self.session.apply(plan)
        self.assertFalse(self.api.writes)
        row = self.session.apply(plan, confirmed=True)
        self.assertEqual(self.api.writes, [("ac", "lid", 0), ("ac", "sleep", 0)])
        with self.assertRaises(ValueError):
            self.session.apply(plan, confirmed=True)
        reopened = PowerSession(self.path, self.api)
        reopened.apply(reopened.restore(row), confirmed=True)
        self.assertEqual(self.api.values, old)
        self.assertEqual(reopened.history()[-1][-1], "已恢复")

    def test_stale_plan_and_external_change(self):
        plan = self.session.preview("screen", "dc", 5)
        self.api.scheme = str(uuid4())
        with self.assertRaises(ValueError):
            self.session.apply(plan, confirmed=True)
        self.assertFalse(self.api.writes)
        row = self.session.apply(self.session.preview("screen", "dc", 5), confirmed=True)
        self.assertEqual(self.api.values["dc", "screen"], 300)
        self.api.values["dc", "screen"] = 90
        with self.assertRaises(ValueError):
            self.session.restore(row)
        with self.assertRaises(ValueError):
            self.session.preview("sleep", "dc", 0)
        self.assertEqual(self.api.values["dc", "screen"], 90)

    def test_partial_failure(self):
        old = self.api.values.copy()
        self.api.fail = "sleep"
        with self.assertRaisesRegex(ValueError, "已回退"):
            self.session.apply(self.session.preview("lid"), confirmed=True)
        self.assertEqual(self.api.values, old)
        self.assertEqual(self.session.history()[0][-1], "已回退")

    def test_ai_denial(self):
        calls = []

        def ask(data):
            calls.append(data)
            return dict(topic="lid", supply="ac", reason="接电保持运行")
        suggestion = advise("合盖下载", ask, lambda _: Denial("保留睡眠"))
        self.assertEqual(suggestion.topic, "")
        self.assertIn("保留睡眠", calls[-1]["denial"]["message"])
        self.assertFalse(self.api.writes)
