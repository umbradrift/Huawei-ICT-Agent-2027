from pathlib import Path
import json
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import Mock, patch
from uuid import uuid4

from src.assistant.builtin import build
from src.assistant.catalog import Context
from src.assistant.machine import capture_once, packaged
from src.assistant.tasks import Session, Journal, step
from src.game_capture import GameWindow, CaptureError
from src.performance_tuning import TuningLog


class MachineTests(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.c = build()
        self.ctx = Context(self.root, destination=self.root, token=uuid4().hex)
        self.task = Session.create(Journal(self.root/"tasks.db"),self.c,"游戏掉帧，排查并对比")

    def test_tools_and_actual_env(self):
        from src.desk import TOOLS
        from src.assistant.exchange import CARDS
        self.assertEqual(len(self.c.tools), 105 + len(TOOLS) + len(CARDS))
        for t in self.c.tools.values():
            self.assertTrue(all(t.manual()[k] for k in ("risk","confirmation","undo","on_error")))
        dev = self.c.execute("developer",{},self.ctx)
        self.assertIn("python",dev.local)
        env = self.c.execute("venv",{},self.ctx)
        self.assertTrue(Path(env.local).is_file())
        result = self.c.execute("processes",{"sort":"memory"},self.ctx)
        self.assertGreater(result.metrics["count"],0)
        self.assertNotIn("PID",result.fact)

    def test_clipboard_notification_privacy(self):
        self.ctx.text = "private personal\nprivate personal\n截止日期"
        self.task.plan([step("clipboard",{"action":"unique"}),step("notifications")])
        self.task.perform(self.ctx)
        self.task.perform(self.ctx)
        self.assertEqual(self.task.private[1].count("private"),1)
        self.assertTrue(self.task.private[2].startswith("需核对\n截止日期"))
        self.assertNotIn("private",json.dumps(self.task.s))

    def test_diagnostics_with_controlled_reader(self):
        fixtures = {"network":[{"v4":"Internet","v6":"None"}],
                    "web":{"dns":True, "status":200}, "echo":[{"ms":15},{"ms":-1},{"ms":30}],
                    "hardware":[{"cpu":"demo","gpu":["model"],"ram":32*2**30}],
                    "device":[{"name":"device-name","code":22,"kind":"USB"}]}
        self.ctx.reader = Mock(side_effect=lambda k:fixtures[k])
        self.task.plan([step("hardware"),step("devices"),step("network")])
        for _ in range(3):
            self.task.perform(self.ctx)
        hardware, device, network = self.task.payload()["results"]
        self.assertEqual(hardware["metrics"]["ram_gib"],32)
        self.assertIn("device-name",self.task.private[2])
        self.assertNotIn("device-name",device["fact"])
        self.assertEqual(network["metrics"]["responded"],3)
        self.assertEqual(network["metrics"]["unanswered"],1)
        self.assertEqual(network["metrics"]["rtt_ms"],[15,30])
        self.ctx.reader = Mock(side_effect=OSError())
        self.assertEqual(self.c.execute("network",{},self.ctx).status,"missing")

    def test_existing_game_log_to_task(self):
        log = self.ctx.log = TuningLog(self.root/"tuning.db")
        self.ctx.binding = ("demo", 100, 1.)
        session = log.begin("demo",100,"private scene",100,20,{"resolution":"high"},
                            complete=True,process_started=1.)
        sample = dict(game="demo",scene="private scene",target_fps=100,metric="frame",seconds=20,
                      p99_ms=30.,long_frames_per_min=12,status="investigate")
        log.collect(session,lambda _:sample)
        self.task.plan([step("performance"),step("tune"),step("trial")])
        self.task.perform(self.ctx)
        self.task.handoff(Mock())
        log.propose(session,lambda _:dict(action="adjust",setting="resolution",value="low",reason="GPU"))
        log.confirm_change(session,"low")
        log.collect(session,lambda _:{**sample,"p99_ms":25.,"long_frames_per_min":10})
        self.task.reconcile(True,"已采样")
        self.task.perform(self.ctx)
        result = self.task.payload()["results"][-1]
        self.assertEqual(result["metrics"]["verdict"],"observed_improvement")
        self.assertNotIn("private scene",json.dumps(self.task.payload()))
        self.ctx.binding = ("demo",100,2.)
        self.assertEqual(self.c.execute("trial",{},self.ctx).status,"missing")
        self.assertTrue(self.c.execute("graphics",{"topic":"resolution"},self.ctx).local)

    @patch("src.assistant.machine.windows")
    @patch("src.windows_game_capture.grab")
    def test_window_only_no_fallback(self,grab,windows):
        selection = (GameWindow(1,20,123,"demo.exe"),"sample")
        windows.return_value = [selection]
        grab.return_value = b"one-frame"
        self.assertEqual(capture_once(selection),b"one-frame")
        grab.assert_called_once_with("window",selection[0],None)
        grab.side_effect = CaptureError("no frame",fallback_allowed=True)
        with self.assertRaises(ValueError):
            capture_once(selection)
        windows.return_value = []
        with self.assertRaises(ValueError):
            capture_once(selection)
        self.assertEqual(grab.call_count,2)

    @patch("src.assistant.machine.Windows")
    def test_window_focus_recheck(self,windows):
        api = windows.return_value
        self.ctx.window = GameWindow(99,20,123,"demo.exe")
        api.bind.return_value = self.ctx.window
        api.foreground.return_value = 99
        self.assertEqual(self.c.execute("window",{"action":"focus"},self.ctx).status,"ok")
        api.inspect.return_value = None
        with self.assertRaises(ValueError):
            self.c.execute("window",{"action":"left"},self.ctx)
        api.user.MoveWindow.assert_not_called()

    def test_packaged_and_fixed_apps(self):
        rows = [{"name":"sample","id":"Vendor.App_abcdef1234567!App"},
                {"name":"unregistered","id":"c:/arbitrary.exe"}]
        self.assertEqual(packaged(lambda _:rows),[("sample",rows[0]["id"])])
        with self.assertRaises(ValueError):
            self.c.require("launch",{"app":"other.exe"})
        with patch.dict("os.environ",{"SystemRoot":str(self.root)}), \
                patch("src.assistant.machine.require_windows"), patch("src.assistant.machine.subprocess.Popen") as start:
            (self.root/"explorer.exe").touch()
            self.ctx.reader = lambda _:rows
            self.ctx.window = ("sample",rows[0]["id"])
            self.task.plan([step("package")])
            self.task.perform(self.ctx)
            self.assertEqual(self.task.s["state"],"verify")
            self.task.reconcile(True,"核对窗口")
            self.assertEqual(self.task.s["results"][0]["status"],"confirmed")
            self.assertFalse(start.call_args.kwargs["shell"])
