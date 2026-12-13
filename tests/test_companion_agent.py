"""Exercise only the batch-five integration, with Windows surfaces simulated."""
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch
from zipfile import ZipFile

from src.assistant.builtin import build
from src.assistant.catalog import Context, Output
from src.assistant.tasks import Conflict, Journal, Session, step
from src.companion import AGENT, environment, learning, requested, workflows
from src.companion.agent_panel import AgentPanel
from src.desktop_experience import App, Experience
from src.system_tools.report import Report, Entry, changes


def check():
    pass


class Collaboration(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.db = Journal(self.root/"tasks.db")
        self.catalog = build()
        self.s = Session.create(self.db,self.catalog,"private goal")

    def test_panel_startup(self):
        host = Mock()
        host.screenshot_panel.library.path = self.root/"main.db"
        with patch("src.everyday.panels.tk"), patch("src.everyday.panels.ttk"), \
                patch("src.everyday.panels.ScrolledText"), patch("src.companion.base.ttk"), \
                patch("src.companion.environment.collect") as collect, \
                patch("src.companion.environment.devices.windows") as windows:
            for key,(name,_) in AGENT.items():
                self.assertEqual(self.catalog.tools[key].mode,"panel")
                self.assertEqual(requested(name),key)
                self.assertFalse(AgentPanel(Mock(),host,key).busy)
            windows.assert_not_called()
            collect.assert_not_called()

    def test_lesson(self):
        app = App("Editor","scope","1")
        t = Experience(app)

        def view(state):
            row = dict(name="自动换行",role="CheckBox",state=state,actions=["toggle"])
            return dict(controls=[row],private=False,limited=False)
        before,after = view("关"),view("开")
        action, = learning.choices(before)
        saved = learning.record(t,action,before,after)
        lesson = saved.lesson("开启换行","")
        self.assertEqual(lesson.steps[0].locate(before),1)
        self.assertIsNone(lesson.steps[0].locate(after))
        for bad in (before,dict(after,limited=True),dict(after,private=True)):
            with self.assertRaises(ValueError):
                learning.record(t,action,before,bad)
        with self.assertRaises(ValueError):
            learning.record(saved,action,before,after)
        self.assertEqual(len(saved.records),1)

    def test_manual(self):
        panel = Mock()
        panel.service.library.path = self.root/"main.db"
        panel.app = App("Editor","scope","1")
        l = panel.learning = learning.Learning(panel)
        l.receive(panel.app,"query","没有可用教程")
        self.assertIsNone(l.draft)
        l.receive(panel.app,"query","官网\nhttps://example.org\n打开菜单")
        with patch.object(l,"check"), patch("src.companion.learning.simpledialog.askstring",return_value="已验证"), \
                patch("src.companion.learning.confirm",side_effect=[False,True]):
            l.keep()
            self.assertFalse(l.db().rows("handbook","scope"))
            l.keep()
        self.assertEqual(len(l.db().rows("handbook","scope")),1)
        panel.app = App("Editor","scope","2")
        with patch("src.companion.learning.select_one",return_value=0), \
                patch("src.companion.learning.messagebox.askyesno",return_value=False):
            l.manuals()
        self.assertIn("版本不同",panel.log.call_args.args[0])

    def test_workspace_and_rollback(self):
        row = (SimpleNamespace(executable="Test.exe"),"Private title")
        before,after = (0,0,600,400),(600,0,1200,800)
        layout = [["screen",[0,0,1920,1080],100,True]]
        with patch.object(environment,"topology",return_value=layout) as topology, \
                patch.object(environment,"bounds",return_value=after) as bounds, \
                patch.object(environment.devices,"windows",return_value=[row]), \
                patch.object(environment.devices,"place",return_value=(before,after)) as place:
            data = environment.capture([row])
            self.assertNotIn("Private",str(data))
            bounds.return_value = before
            moves = environment.plan(data,None)
            reverse = []
            with self.assertRaises(ValueError):
                environment.apply(moves,layout,reverse)
            environment.apply(moves,layout,reverse,confirmed=True)
            self.assertEqual(reverse,[(row,after,before)])
            with self.assertRaises(ValueError):
                environment.apply(reverse,layout,[],confirmed=True)
            bounds.return_value = after
            place.return_value = (after,before)
            environment.apply(reverse,layout,[],confirmed=True)
            topology.return_value = []
            with self.assertRaises(ValueError):
                environment.plan(data,None)

    def test_changes(self):
        sample = Report([Entry("软件","id","demo","v2")],[],{"软件"})
        with patch.object(environment.snapshot,"capture",return_value=sample), \
                patch.object(environment.diagnose,"update_report",return_value=Report()), \
                patch.object(environment.diagnose,"storage_report",return_value=Report()):
            now,_ = environment.collect(check)
        lines = changes({"软件":{"id":["demo","v1"]},"驱动":{}},now)
        self.assertIn("v1 → v2","\n".join(lines))
        self.assertIn("跳过","\n".join(lines))

    def pipeline(self):
        source = self.root/"demo.zip"
        with ZipFile(source,"w") as z:
            z.writestr("docs/lecture.txt","图论作业 截止 2027-05-01 10:00\n第二段")
        self.s.plan(workflows.recipe("图论"))
        self.s.perform(Context(self.root,inputs=(source,),destination=self.root))
        self.assertEqual(self.s.s["state"],"review",self.s.private)
        self.s.perform(Context(self.root,destination=self.root))
        self.assertEqual(self.s.s["state"],"review",self.s.private)
        return [r["receipt"] for r in self.s.s["results"]]

    def test_bundle_review(self):
        _,receipt = self.pipeline()
        file = Path(receipt["root"])/"资料摘录.docx"
        with ZipFile(file) as archive:
            self.assertIn("图论",archive.read("word/document.xml").decode())
        with self.assertRaises(ValueError):
            self.s.validate(step("courses",source=1))
        for key,phrase in [("courses","2027-05-01"),("memories","图论")]:
            text = workflows.read_draft(Context(self.root),receipt,key)
            self.assertIn(phrase,text)
            panel = Mock()
            with patch("src.assistant.panel.select_one",return_value=0):
                self.s.handoff(lambda k: workflows.present(panel,k,text))
            self.assertEqual(self.s.s["state"],"verify")
            with self.assertRaises(ValueError):
                workflows.resume(self.s,"")
            (panel.add_task if key=="courses" else panel.write).assert_called_once()
            self.s.reconcile(True,"已确认")
        self.assertIn("人工",workflows.evidence(self.s,check)[0])

    def test_modified_output_stops_all(self):
        first,second = self.pipeline()
        (Path(first["root"])/"extra.txt").touch()
        self.assertEqual(workflows.evidence(self.s,check)[1],[2])
        with self.assertRaises(ValueError):
            workflows.rollback(self.s,[2],check,confirmed=True)
        self.assertTrue(Path(second["root"]).exists())
        (Path(second["root"])/"记忆草稿.txt").write_text("changed")
        with self.assertRaises(ValueError):
            workflows.read_draft(Context(self.root),second,"memories")

    def test_reverse(self):
        self.pipeline()
        with self.assertRaises(ValueError):
            workflows.rollback(self.s,[2,1],check)
        result = workflows.rollback(self.s,[2,1],check,confirmed=True)
        self.assertLess(result.index("#2"),result.index("#1"))
        self.assertEqual(self.s.s["state"],"paused")
        self.assertEqual(len(list(self.root.glob("ICT-withdrawn-*"))),2)
        self.assertTrue((self.root/"demo.zip").is_file())

    def test_habits(self):
        for i in range(2):
            s = Session.create(self.db,self.catalog,"private")
            s.plan([step("word_bundle",{"keyword":"secret"}),step("archives",{"action":"pack"})])
            s.record(Output("模拟"))
            s.record(Output("模拟"))
            s.close()
        found = workflows.habits(self.db,self.catalog)
        self.assertEqual(found,[(step("archives",{"action":"pack"}),2)])
        self.assertNotIn("secret",str(found))

    def test_templates_and_intervention(self):
        self.s.plan(workflows.recipe("private"))
        steps = workflows.outline(self.s)
        self.assertNotIn("private",str(steps))
        plan = workflows.instantiate(self.catalog,steps,lambda *_:"new")
        new = Session.create(self.db,self.catalog,"new")
        new.plan(plan,recipe=True)
        stale = Session(self.db,self.catalog,self.db.load(new.s["id"]))
        new.pause()
        with self.assertRaises(Conflict):
            stale.pause()
        restored = Session(self.db,self.catalog,self.db.load(new.s["id"]))
        workflows.resume(restored,"接管完成")
        self.assertEqual(restored.s["queue"],plan)
        self.assertEqual(restored.s["notes"],["接管完成"])
        self.assertEqual(restored.s["state"],"review")
        self.assertIn("下一步",workflows.status(restored))

    def test_window_receipts_require_same_process_and_layout(self):
        from src.assistant.machine import window_id
        from src.game_capture import GameWindow
        win = GameWindow(50,23,2026.0,"app.exe")
        area = (0,0,600,400)
        self.s.plan([step("launch",{"app":"notepad"}),step("window",{"action":"left"})])
        self.s.record(Output("打开",receipt={"window":window_id(win)}))
        self.s.record(Output("左半屏",receipt={"window":window_id(win),"rect":list(area)}))
        self.assertNotIn("app.exe",str(self.s.payload()))
        with patch("src.assistant.machine.windows",return_value=[(win,"Private")]) as apps, \
                patch.object(environment,"bounds",return_value=area) as bounds:
            text,files = workflows.evidence(self.s,check)
            self.assertIn("状态全部通过",text)
            self.assertNotIn("Private",text)
            self.assertFalse(files)
            bounds.return_value = (0,0,605,400)
            self.assertIn("布局已改变",workflows.evidence(self.s,check)[0])
            apps.return_value = [(GameWindow(50,23,2027.0,"app.exe"),"Private")]
            self.assertEqual(workflows.evidence(self.s,check)[0].count("无法复核窗口"),2)

    def test_interrupted_withdrawal_never_replays(self):
        self.pipeline()
        def stop():
            if self.s.s["results"][1]["status"]=="withdrawn":
                raise InterruptedError("已停止")
        with self.assertRaisesRegex(ValueError,"已停止"):
            workflows.rollback(self.s,[2,1],stop,confirmed=True)
        restored = Session(self.db,self.catalog,self.db.load(self.s.s["id"]))
        self.assertEqual([r["status"] for r in restored.s["results"]],["ok","withdrawn"])
        self.assertEqual(restored.s["state"],"paused")
        self.assertFalse(restored.s["queue"])
        with self.assertRaises(ValueError):
            workflows.rollback(restored,[2,1],check,confirmed=True)

    def test_chat_to_catalog_and_host(self):
        from src.game_capture_app import CaptureApp
        from src.companion import GAMES
        host = Mock()
        for key,(title,_) in {**GAMES,**AGENT}.items():
            with self.subTest(key=key):
                self.assertTrue(CaptureApp.local_request(host,title))
                host.open_task_panel.assert_called_with(host.chat.window,key,title)
                self.catalog.handlers[key](host,"owner","goal")
                host.open_task_panel.assert_called_with("owner",key,"goal")
