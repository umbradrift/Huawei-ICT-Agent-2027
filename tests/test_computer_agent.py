import json
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from src import computer_agent as agent
from src.game_capture_app import CaptureApp
from src.computer_panel import ComputerPanel
from src.performance_tuning import TuningLog
from src.software_inventory import SoftwareLog, App


GOAL = "最近玩游戏卡，C 盘也快满了"


def probe(key):
    return {
        "resource": {"cpu": 97, "memory": 62, "available": 3},
        "disk": {"free": 3, "percent": 1}, "temperature": None,
        "device": [{"code": 22, "name": "private-device"}],
        "network": [{"v4": "Internet", "v6": ""}], "crash": [],
    }[key]


class CombinedChecks(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.base = Path(tmp.name)
        self.data = self.base / "data"
        self.data.mkdir()

    def test_routes(self):
        self.assertEqual(agent.suggest(GOAL), tuple(agent.TOOLS))
        host = SimpleNamespace(chat=SimpleNamespace(window="chat"))
        with patch("src.game_capture_app.ComputerPanel") as panel:
            for text in [GOAL, "/pc " + GOAL]:
                self.assertTrue(CaptureApp.local_request(host, text))
                panel.assert_called_with("chat", host, GOAL)
        for text in ["C盘快满了", "最近玩游戏卡吗", "/diag " + GOAL, "/disk " + GOAL,
                     "/desktop " + GOAL, "安装MOD后游戏闪退，C盘满了", "游戏掉帧怎么办"]:
            self.assertFalse(agent.requested(text), text)

    def test_plan_cannot_set_targets_or_add_tools(self):
        self.assertEqual(agent.plan("检查", lambda _: {"tools": ["space"]}), ("space",))
        for response in [{"tools": ["space"], "root": "C:"}, {"tools": ["space", "space"]},
                         {"tools": ["install"]}, {"tools": [{}]}]:
            with self.assertRaises(ValueError):
                agent.plan("检查", lambda _: response)
        with self.assertRaises(ValueError):
            agent.run("检查", ["health", "space"], reader=self.fail, data=self.data)

    def test_real_directory_and_sqlite_history(self):
        files = self.base / "sample"
        folder = files / "private-folder"
        folder.mkdir(parents=True)
        (folder / "demo.txt").write_bytes(b"abc")
        history = SoftwareLog(self.data / "software.sqlite3")
        for v in ("1", "2"):
            history.record([App("key", "private-title", v)])
        log = TuningLog(self.data / "performance.sqlite3")
        session = log.begin("private-game", 1, "private-scene", 90, 30, {"quality": "high"},
                            complete=True, process_started=21)
        log.collect(session, lambda _: {"status": "investigate", "target_fps": 90,
                                        "p99_ms": 27.4, "long_frames_per_min": 5})
        before = {p: p.read_bytes() for p in self.base.rglob("*") if p.is_file()}
        result = agent.run(GOAL, agent.suggest(GOAL), data=self.data, reader=probe, log=log,
                           binding=("private-game", 1, 21), root=files)
        report = result.render()
        self.assertIn("27.40 ms", report)
        self.assertIn("3 B", report)
        self.assertIn("1 条相关登记变化", report)
        self.assertEqual(set(row.tool for row in result.rows), set(agent.TOOLS))
        for name in ["private-game", "private-scene", "private-device", "private-title", "private-folder"]:
            self.assertIn(name, report)
            self.assertNotIn(name, json.dumps(result.payload()))
        self.assertEqual(before, {p: p.read_bytes() for p in self.base.rglob("*") if p.is_file()})
        wrong = agent.run(GOAL, ["performance"], data=self.data, reader=self.fail, log=log,
                          binding=("private-game", 1, 22))
        self.assertFalse(wrong.payload()["evidence"])

    def test_partial_failure_and_invalid_evidence(self):
        (self.data / "software.sqlite3").write_bytes(b"bad database")
        result = agent.run(GOAL, ["software", "health", "performance"], data=self.data, reader=probe)
        self.assertIn("检查失败", result.render())
        self.assertIn("缺少记录", result.render())
        self.assertIn("97%", result.render())
        for ids in [[1], [999], [True], [2, 2], []]:
            with self.assertRaises(ValueError):
                result.summarize(lambda _: {"evidence": ids, "summary": "待核对"})
        text = result.summarize(lambda _: {"evidence": [5], "summary": "瞬时负载较高"})
        self.assertIn("第 5 项 · 处理器和内存", text)

    def test_stop_during_diagnostics(self):
        calls = []
        def read(key):
            calls.append(key)
            return probe(key)
        result = agent.run(GOAL, ["health", "software"], data=self.data, reader=read,
                           cancel=lambda: len(calls) == 2)
        self.assertTrue(result.stopped)
        self.assertEqual(calls, ["crash", "network"])
        self.assertEqual(len(result.rows), 2)

    def test_cancel_scope_and_model_preview(self):
        from unittest.mock import Mock
        panel = ComputerPanel.__new__(ComputerPanel)
        panel.window, panel.services, panel.note = Mock(), Mock(), Mock()
        panel.goal = Mock()
        panel.goal.get.return_value = GOAL
        panel.flags = {"space": Mock()}
        panel.submit = Mock()
        with patch("src.computer_panel.filedialog.askdirectory", return_value=""):
            panel.start()
        panel.submit.assert_not_called()
        with patch("src.computer_panel.chat_endpoint") as endpoint, patch("src.computer_panel.ttk.Button") as button:
            endpoint.return_value = SimpleNamespace(base="https://test.invalid", model="sample")
            panel.propose()
            panel.submit.assert_not_called()
            self.assertIn(GOAL, panel.services.show_text.call_args.args[1])
            button.call_args_list[1].kwargs["command"]()
            panel.submit.assert_not_called()

    def test_stop_before_scan(self):
        seen = []
        result = agent.run(GOAL, ["software", "space"], data=self.data, root=self.base,
                           reader=self.fail, progress=seen.append, cancel=lambda: bool(seen))
        self.assertTrue(result.stopped)
        self.assertEqual(seen, ["software"])
        self.assertIn("已停止", result.render())
        self.assertFalse(any(self.data.iterdir()))
        with self.assertRaises(ValueError):
            result.summarize(self.fail)
