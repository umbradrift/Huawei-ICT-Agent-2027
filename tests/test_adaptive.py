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

    def test_recommended_domains(self):
        from src.desk.team import recommend,briefs
        t = Session.create(self.db,self.catalog,"电脑运行慢，备份文件")
        self.assertEqual(set(recommend(t)),{"system","files"})
        self.assertFalse(t.s["queue"])
        self.assertIn("backup",[c["id"] for c in briefs(t,["system","files"])[1]["cards"]])
        t.change("restrict",denied=["backup"])
        self.assertEqual(list(recommend(t)),["system"])
        t.change("limit",calls=1,decisions=1)
        self.assertFalse(recommend(t))

    def test_history_promotion_and_regression(self):
        from src.desk.patterns import ranked_history
        for i in range(5):
            t = Session.create(self.db,self.catalog,"私有路径")
            t.plan([step("find",{"keyword":"机密"}),step("backup",source=1)])
            t.record(Output("found",receipt={"files":{"a":"b"}}))
            t.record(Output("end",status="ok" if i<3 else "failed"))
            t.close(cancelled=i>=3)
            history = ranked_history(self.db,self.catalog)
            if i==1:
                self.assertEqual(history[0][0],"建议试用")
            if i==2:
                self.assertEqual(history[0][0],"推荐复用")
        self.assertEqual(history[0][:3],("近期连续失败，建议回退",3,5))
        self.assertNotIn("机密",str(history))
        self.assertNotIn("私有路径",str(history))

    def test_repair_only_damaged_branch(self):
        from src.desk.dependencies import repair_graph
        self.sources()
        self.t.perform(Context(self.root,sources=(2,1),destination=self.root))
        path, = verified_files(self.t.s["results"][0]["receipt"])
        path.write_text("changed")
        draft,links,origins = repair_graph(self.t,[1])
        self.assertEqual([p["tool"] for p in draft],["page_text","manifest"])
        self.assertEqual(links,{"5":[2,4]})
        self.t.change("repair",queue=draft,repair_links=links,repair_origins=origins,state="review")
        self.t.perform(Context(self.root,inputs=(self.root/"alpha.html",),destination=self.root))
        t = Session(self.db,self.catalog,self.db.load(self.t.s["id"]))
        with self.assertRaises(ValueError):
            t.perform(Context(self.root,sources=(4,2),destination=self.root))
        t.perform(Context(self.root,sources=(2,4),destination=self.root))
        self.assertEqual([r["replaces"] for r in t.s["results"][-2:]],[1,3])
        self.assertEqual(path.read_text(),"changed")
        self.assertFalse(t.s["repair_links"])

    def test_replacement_keeps_unrelated_downstream(self):
        from src.desk.objectives import Goals,match
        nodes = [step("page_text"),step("page_links"),step("manifest",source=1),
                 step("manifest",source=2),step("doc_stats",source=3)]
        rows = [dict(id=i,step=p,status="ok",tool=p["tool"],receipt={"files":{"a":"b"}})
                for i,p in enumerate(nodes+[nodes[0]],1)]
        self.assertEqual(match(Goals(nodes=nodes),rows),{1:6,2:2,4:4})

    def test_join_requires_all_parents(self):
        from src.desk.intent import without,blocked
        from src.desk.rehearsal import JOIN_GOAL
        from src.desk.planning import propose
        from src.desk.objectives import local_evidence
        t = Session.create(self.db,self.catalog,JOIN_GOAL)
        t.plan(propose(t))
        from src.desk.control import flow
        from src.desk.dependencies import graph
        self.assertEqual(flow(t.s,self.catalog)[-1][2],"汇合 #1、#2")
        self.assertEqual(graph(t,t.s["queue"])[-1][0].after,(1,2))
        self.assertEqual([p["tool"] for p in without(t,0)],["page_tables"])
        for _ in range(2):
            t.record(Output("ok",receipt={"files":{"a":"b"}}))
        for sources in [(),(2,1)]:
            with self.assertRaises(ValueError):
                t.perform(Context(self.root,sources=sources,destination=self.root))
        t.record(Output("unused",receipt={"files":{"x":"y"}}))
        self.assertFalse(local_evidence(t.s))
        t = Session.create(self.db,self.catalog,"不要分别提取网页正文")
        self.assertTrue(blocked(t.s,step("page_text")))
