from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from src.assistant.builtin import build
from src.assistant.catalog import Context, Output
from src.assistant.tasks import Journal,Session,step
from src.assistant.approval import Approval
from src.assistant.outputs import verified_files
from src.desk.dependencies import ledger,join_inputs
from src.desk.execution import undo_plan


class Adaptive(TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.db = Journal(self.root/"tasks.db")
        self.catalog = build()
        self.t = Session.create(self.db,self.catalog,"整理材料")

    def sources(self):
        self.t.plan([step("page_text"),step("page_text"),step("manifest")],recipe=True)
        for name in ("alpha","beta"):
            html = self.root/(name+".html")
            html.write_text("<p>"+name+"</p>")
            self.t.perform(Context(self.root,inputs=(html,),destination=self.root))
        self.t = Session(self.db,self.catalog,self.db.load(self.t.s["id"]))

    def test_join_and_undo(self):
        self.sources()
        self.t.perform(Context(self.root,sources=(2,1),destination=self.root))
        rows = self.db.load(self.t.s["id"])["results"]
        self.assertEqual(rows[-1]["sources"],[2,1])
        out, = verified_files(rows[-1]["receipt"])
        for n,name in enumerate(("alpha","beta"),1):
            self.assertIn(name,out.read_text())
            self.assertEqual([r["id"] for r in undo_plan(self.t,n)],[3,n])
        self.assertIn("#2、#1",ledger(self.t))

    def test_changed_join(self):
        self.sources()
        for ids in [(1,1),(1,3),(True,2)]:
            with self.assertRaises(ValueError):
                join_inputs(self.t,step("manifest"),ids)
        ctx = Context(self.root,sources=(1,2),destination=self.root)
        approval = Approval(self.t,ctx)
        ctx.sources = (2,1)
        with self.assertRaises(ValueError):
            approval.consume(self.t,ctx)
        path, = verified_files(self.t.s["results"][0]["receipt"])
        path.write_text("tampered")
        self.t.perform(ctx)
        self.assertEqual(self.t.s["results"][-1]["status"],"failed")

    def test_substitute_preserves_tail_and_edges(self):
        self.t.change("settings",recovery=1)
        self.t.plan([step("hardware"),step("page_text"),step("manifest",source=2)])
        self.t.record(Output("missing",status="missing"))
        self.assertEqual([(p["tool"],p["source"]) for p in self.t.s["queue"]],
                         [("checkup",0),("page_text",0),("manifest",3)])

    def test_defer_without_loop(self):
        self.t.change("settings",recovery=1)
        self.t.plan([step("page_text"),step("manifest",source=1),step("hardware")])
        self.t.record(Output("failed",status="failed"))
        self.assertEqual(self.t.s["queue"][0]["tool"],"hardware")
        self.t.record(Output("ok"))
        self.t.record(Output("failed",status="failed"))
        self.assertFalse(self.t.s["queue"])
        self.assertEqual(len(self.t.s["retry_tail"]),2)
