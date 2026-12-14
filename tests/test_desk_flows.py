from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch,Mock
from contextlib import ExitStack
from src.assistant.builtin import build
from src.assistant.tasks import Journal,Session,step
from src.assistant.catalog import Output
from src.desk import flows,open_desk


class Flows(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.catalog = build()
        self.db = Journal(self.root/"task.db")
        self.session = Session.create(self.db,self.catalog,"先查找报告再备份")

    def test_skill_rebind(self):
        from src.desk.patterns import portable
        from src.assistant.builtin import build
        from src.assistant.tasks import step
        data = dict(items=[step("find",{"keyword":"上次项目"},why="旧路径")],
                    route="agentarts",rule={},parent=4)
        copy = portable(build(),data)
        self.assertNotIn("上次项目",str(copy))
        self.assertNotIn("旧路径",str(copy))
        self.assertEqual(copy["route"],"default")
        self.assertNotIn("parent",copy)

    def test_references(self):
        steps = [step("find",{"keyword":"private"}),step("hardware"),step("backup",source=1)]
        with self.assertRaises(ValueError):
            flows.edit(steps,[1,2,0])
        with self.assertRaises(ValueError):
            flows.edit(steps,[2,1])
        items = flows.edit(steps,[1,0,2])
        self.assertEqual(items[2]["source"],2)
        template = flows.generic(self.catalog,items)
        self.assertNotIn("private",str(template))
        flows.verify(self.catalog,template,"先查找再备份")
        result = flows.repeat(self.catalog,template,0,3)
        self.assertEqual(result[-1]["source"],4)
        with self.assertRaises(ValueError):
            flows.repeat(self.catalog,template,2,3)

    def test_offline(self):
        s = self.session
        s.change("studio",route="auto")
        self.assertEqual(flows.route(s),"offline")
        s.change("studio",route="offline")
        self.assertEqual(flows.route(s,True),"offline")

    def test_empty(self):
        s = self.session
        s.plan(flows.propose(s))
        s.change("studio",branch=flows.branch(s,"empty","recover"))
        s = Session(self.db,self.catalog,self.db.load(s.s["id"]))
        s.record(Output("未找到",metrics={"count":0,"partial":False}))
        self.assertEqual(s.s["state"],"review")
        self.assertEqual(s.s["queue"][0]["tool"],"recover")
        self.assertFalse(s.s["branch"])
        self.assertEqual(len(s.s["results"]),1)

    def test_partial_and_rejection(self):
        for status in ("denied","ok"):
            s = Session.create(self.db,self.catalog,"先查找报告再备份")
            s.plan(flows.propose(s))
            s.change("studio",branch=flows.branch(s,"empty","recover"))
            s.record(Output("不确定",metrics={"count":0,"partial":True},status=status))
            self.assertFalse(s.s["queue"])

    def test_error(self):
        s = self.session
        s.plan([step("hardware")])
        s.change("studio",branch=flows.branch(s,"error","checkup"))
        s.record(Output("异常",status="failed"))
        self.assertEqual(s.s["queue"][0]["tool"],"checkup")
        with self.assertRaises(ValueError):
            flows.branch(s,"error","backup")

    def test_benchmark(self):
        self.assertIn("12/12",flows.benchmark(self.catalog))

    def test_ui_entries(self):
        host = Mock()
        host.screenshot_panel.library.path = self.root/"gallery.db"
        with ExitStack() as stack:
            for name in ("tk","ttk","ScrolledText"):
                stack.enter_context(patch("src.everyday.panels."+name))
            stack.enter_context(patch("src.companion.base.ttk"))
            for key in ("studio","system_lab","app_lab","clip_lab","daily_lab","submit_pack","projects","project_search"):
                panel = open_desk(Mock(),host,key,"")
                self.assertEqual(panel.data,self.root)
                if key=="studio":
                    panel.ask = lambda *args:"先备份再整理桌面"
                    panel.generate()
                    self.assertEqual(panel.items[0]["tool"],"backup")
                if key=="projects":
                    panel.select(panel.db.add("project","local","样例",dict(title="样例",tags=[]),confirmed=True))
                    panel.bind("task",self.session.s["id"])
                    self.assertEqual(len(panel.attached()),1)
