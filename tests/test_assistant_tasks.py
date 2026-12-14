from pathlib import Path
from tempfile import TemporaryDirectory
import json
import unittest
from unittest.mock import Mock, patch

from src.assistant.builtin import build, PANELS
from src.assistant.catalog import Context, Tool, Output
from src.assistant.tasks import Journal, Session, Conflict, step
from src.assistant.panel import TaskCenter
from src.game_capture_app import CaptureApp


class MainTasks(unittest.TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.catalog = build()
        self.journal = Journal(self.root / "tasks.sqlite3")
        self.s = Session.create(self.journal, self.catalog, "查找实验报告再备份")
        self.ctx = Context(self.root, root=self.root)

    def test_approval_replacement_and_reuse(self):
        from src.assistant.approval import Approval
        self.s.plan([step("find", {"keyword":"x"})])
        f = self.root/"sample"
        f.write_bytes(b"a")
        self.ctx.inputs = (f,)
        ticket = Approval(self.s,self.ctx)
        f.write_bytes(b"ab")
        with self.assertRaises(ValueError):
            ticket.consume(self.s,self.ctx)
        ticket = Approval(self.s,self.ctx)
        ticket.consume(self.s,self.ctx)
        with self.assertRaises(ValueError):
            ticket.consume(self.s,self.ctx)
        ticket = Approval(self.s,self.ctx)
        self.reload().reject()
        with self.assertRaises(ValueError):
            ticket.consume(self.s,self.ctx)

    def reload(self):
        db = Journal(self.journal.path)
        return Session(db, self.catalog, db.load(self.s.s["id"]))

    def test_desktop_entry_and_handoffs(self):
        with patch("src.game_capture_app.TaskCenter") as center:
            host = Mock()
            for message in ["/agent 查进程", "电脑助手，查进程", "/tasks 查进程"]:
                self.assertTrue(CaptureApp.local_request(host, message))
                center.assert_called_with(host.chat.window, host, "查进程")
        for key in PANELS:
            self.catalog.handlers[key](host, "owner", "task")
            host.open_task_panel.assert_called_with("owner", key, "task")
        with self.assertRaises(ValueError):
            self.catalog.execute("install", {}, self.ctx)

    def test_catalog_and_retrieval(self):
        for goal, expected in [("游戏掉帧", "performance"), ("图片缩放", "images"),
                               ("备份存档", "saves"), ("剪贴板去重", "clipboard")]:
            self.assertIn(expected, [c["id"] for c in self.catalog.search(goal)["cards"]])
        self.assertNotIn("args", self.s.cards()["cards"][0])
        self.assertEqual(self.s.payload()["manuals"], [])
        for page in range(2):
            self.s.decide(dict(action="search", query="", group="", page=page))
            self.s.decide(dict(action="expand", ids=[c["id"] for c in self.s.cards()["cards"][:4]]))
        self.assertEqual(len(self.s.payload()["manuals"]), 6)
        with self.assertRaises(ValueError):
            self.catalog.add(self.catalog.tools["find"], lambda _: None)

    def test_schema_errors_never_claim(self):
        for item in [step("ghost"), step("find", {"keyword": False}), step("space", {"root":"/"}),
                     step("images", {"edge":True, "quality":90, "format":"png"}), step("backup", source=True)]:
            with self.assertRaises(ValueError):
                self.s.plan([item])
        with self.assertRaises(ValueError):
            self.s.decide({"action":"expand","ids":["unknown"]})
        with self.assertRaises(ValueError):
            self.s.decide({"action":"plan","steps":[step("space")]})
        self.assertEqual(self.s.s["rev"], 0)

    def test_plan_perform_then_summarize(self):
        self.s.note("只查找报告，不要备份")
        (self.root / "private-实验报告.docx").write_bytes(b"hello")
        def planner(data):
            if not data["manuals"]:
                return {"action":"expand","ids":["find","backup"]}
            if not data["results"]:
                return {"action":"plan","steps":[step("find", {"keyword":"实验报告"})]}
            self.assertNotIn("private-", json.dumps(data))
            self.assertEqual(data["results"][0]["metrics"]["count"], 1)
            return {"action":"finish","answer":"找到一个匹配文件。","evidence":[1]}
        self.s.think(planner)
        self.assertEqual(self.s.s["state"], "review")
        self.s.perform(self.ctx)
        self.assertIn("private-", self.s.private[1])
        restored = self.reload()
        restored.think(planner)
        self.assertEqual(restored.s["refs"], [1])
        self.assertEqual(restored.s["state"], "done")
        self.assertEqual(len(self.journal.recent()), 1)
        self.journal.remove(restored.s)
        self.assertEqual(self.journal.recent(), [])

    def test_no_double_dispatch_after_power_loss(self):
        self.s.plan([step("install"),step("health")])
        stale = self.reload()
        self.s.claim()
        with self.assertRaises(Conflict):
            stale.claim()
        restored = self.reload()
        self.assertEqual(restored.s["state"], "running")
        with self.assertRaises(ValueError):
            restored.claim()
        restored.reconcile(False, "应用并未安装")
        self.assertEqual(restored.s["queue"], [])
        with self.assertRaises(ValueError):
            restored.decide(dict(action="finish", answer="已完成", evidence=[1]))

    def test_open_panel_is_not_completion(self):
        calls = []
        self.s.plan([step("settings"),step("health")])
        self.s.handoff(calls.append)
        self.assertEqual(calls, ["settings"])
        self.assertEqual(self.s.s["results"], [])
        self.assertEqual(self.reload().s["state"], "verify")
        self.s.reconcile(True, "用户核对了电源设置")
        self.assertEqual(self.s.s["queue"][0]["tool"], "health")
        self.s.reject("这次跳过")
        self.assertEqual(self.s.s["denied"], ["health"])
        self.assertIn("跳过", self.s.payload()["results"][-1]["fact"])

    def test_interrupt_and_resume(self):
        self.s.plan([step("developer"),step("install")])
        self.s.perform(self.ctx)
        self.s.pause()
        continued = self.reload()
        continued.resume()
        self.assertEqual(continued.s["queue"][0]["tool"], "install")
        continued.note("仅查看，不安装")
        self.assertFalse(continued.s["queue"])
        self.assertEqual(len(continued.s["results"]), 1)
        continued.decide({"action":"ask","question":"还要检查什么？"})
        continued.note("结束")
        continued.close(True)
        self.assertEqual(self.reload().s["state"], "cancelled")

    def test_mid_request_cancel(self):
        cancellation = []
        def fake(data):
            cancellation.append(1)
            return {"action":"finish","answer":"ok","evidence":[]}
        self.s.think(fake, lambda: bool(cancellation))
        self.assertEqual(self.reload().s["state"], "paused")

    def test_usage_reservations(self):
        from src.assistant import budget,meter
        from src.desk.team import briefs
        self.s.change("limits",input_limit=100,input_reserve=60,output_reserve=10,
                      input_rate=2,output_rate=5,cost_limit=190)
        with self.assertRaises(ValueError):
            briefs(self.s,["files","game"])
        def ask(data):
            with meter.attempt("model","planner") as sample:
                sample["usage"]=dict(prompt_tokens=55,completion_tokens=6)
            return dict(action="search",query="x",group="",page=0)
        self.s.think(ask)
        s = self.reload()
        self.assertEqual(s.s["decisions"],1)
        self.assertEqual(budget.totals(s.s)["cost"],140)
        self.assertEqual(s.s["state"],"paused")
        with self.assertRaises(ValueError):
            budget.validate(dict(cost_limit=1,input_reserve=2,output_reserve=3))

    def test_unknown_cost(self):
        from src.assistant import budget
        self.s.change("limits",input_reserve=10,input_limit=15)
        self.s.think(Mock(side_effect=TimeoutError))
        self.assertTrue(self.s.s["planner_trace"][0]["failed"])
        self.assertEqual(budget.totals(self.s.s)["input"],10)
        self.s.resume()
        ask = Mock()
        self.s.think(ask)
        ask.assert_not_called()

    def test_discovery_budget_and_failed_endpoint(self):
        picker = Mock(side_effect=[{"action":"search","query":str(i),"group":"","page":0} for i in range(10)])
        self.s.think(picker)
        self.assertEqual(picker.call_count, 10)
        self.s.resume()
        self.s.think(Mock(side_effect=TimeoutError()))
        self.assertEqual(self.s.s["state"], "paused")
        self.s.resume()
        invalid = Mock(return_value={"action":"run","shell":"invalid"})
        self.s.think(invalid)
        self.assertEqual(invalid.call_count, 2)
        self.assertEqual(self.s.s["state"], "paused")

    def test_partial_failure_prevents_stale_followup(self):
        def fail(_):
            raise ValueError("private-folder")
        self.catalog.add(Tool("fault","files","故障","测试","read","none","测试"),fail)
        self.s.plan([step("fault"),step("install")])
        self.s.perform(self.ctx)
        self.assertFalse(self.s.s["queue"])
        self.assertNotIn("private-folder", json.dumps(self.s.payload()))
        self.assertEqual(self.s.s["results"][0]["status"], "failed")

    def test_rejection_invalidation(self):
        self.s.decide(dict(action="expand",ids=["find"]))
        self.s.plan([step("find", {"keyword":"x"})])
        self.s.reject("不允许查找")
        with self.assertRaises(ValueError):
            self.s.plan([step("find", {"keyword":"y"})], model=True)
        self.assertFalse(self.s.s["queue"])

    def test_dependency_and_missing_result(self):
        self.s.plan([step("find", {"keyword":"无此文件"}), step("backup",source=1)])
        self.s.perform(self.ctx)
        self.assertFalse(self.s.s["queue"])
        self.assertIn("没有可交接",self.s.s["error"])
        with self.assertRaises(ValueError):
            self.s.plan([step("backup",source=2)])
        with self.assertRaises(ValueError):
            self.s.plan([step("developer"),step("restore",source=2)])

    def test_confirmation_before_execution(self):
        panel = TaskCenter.__new__(TaskCenter)
        panel.active = self.s
        panel.catalog = self.catalog
        panel.context = Mock(return_value=None)
        panel.background = Mock()
        self.s.plan([step("developer")])
        panel.execute()
        panel.background.assert_not_called()
        self.assertEqual(self.s.s["state"],"review")

    def test_running_task_cannot_be_reconciled_by_second_window(self):
        def active(ctx):
            with self.assertRaises(Conflict):
                self.reload().reconcile(True,"完成")
            return Output("已执行")
        self.catalog.add(Tool("race","system","并发测试","测试","read","none","结果"),active)
        self.s.plan([step("race")])
        self.s.perform(self.ctx)
        self.assertEqual(self.s.s["results"][0]["status"],"ok")

    def test_ask_before_unverified_finish(self):
        self.s.decide(dict(action="finish",answer="已经完成",evidence=[]))
        self.assertEqual(self.s.s["state"],"ask")
        self.assertEqual(self.s.s["answer"],"")

    def test_planner_files_then_feedback_and_reschedule(self):
        file = self.root/"报告.txt"
        file.write_text("private")
        actions = iter([
            {"action":"search","group":"files","query":"查找备份","page":0},
            {"action":"expand","ids":["find","backup"]},
            {"action":"plan","steps":[step("find",{"keyword":"报告"}),step("backup",source=1)]},
            {"action":"search","group":"files","query":"打包","page":0},
            {"action":"expand","ids":["archives"]},
            {"action":"plan","steps":[step("archives",{"action":"pack"},source=1)]},
            {"action":"finish","answer":"已改用普通打包。","evidence":[1,3]},
        ])
        def planner(data):
            self.assertNotIn(str(self.root),json.dumps(data))
            if data["results"]:
                self.assertIn("普通打包",data["results"][1]["fact"])
            return next(actions)
        self.s.think(planner)
        self.s.perform(self.ctx)
        self.s.reject("改用普通打包")
        self.s.think(planner)
        self.s.perform(Context(self.root,inputs=[file],destination=self.root))
        self.s.think(planner)
        self.assertEqual(self.s.s["refs"],[1,3])
        self.assertEqual(self.s.s["state"],"done")

    def test_specialist_dispatch_and_goal_updates(self):
        host = Mock()
        with patch("src.game_capture_app.open_file_task", autospec=True) as opened:
            CaptureApp.open_task_panel(host,"owner","file_manager","文件任务")
            opened.assert_called_once_with("owner",host.screenshot_panel,"文件任务")
        panel = TaskCenter.__new__(TaskCenter)
        panel.active = self.s
        panel.window = "owner"
        panel.host = host
        panel.catalog = self.catalog
        panel.context = Mock(return_value=self.ctx)
        self.s.note("检查但不改动")
        self.s.plan([step("settings")])
        panel.execute()
        host.open_task_panel.assert_called_with("owner","settings","查找实验报告再备份\n检查但不改动")
        self.assertEqual(self.s.s["state"],"verify")
