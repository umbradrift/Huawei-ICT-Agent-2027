from pathlib import Path
from tempfile import TemporaryDirectory
from concurrent.futures import ThreadPoolExecutor
from unittest import TestCase
from unittest.mock import Mock
from src.assistant.builtin import build
from src.assistant.catalog import Context
from src.assistant.tasks import Session,Journal,step
from src.assistant.exchange import workbook
from src.desk.reconcile import prepare,verify,sources
from src.desk.ports import Node,compile_plan,diff
from src.desk.derived import Derived


class CrossCheck(TestCase):
    def setUp(self):
        d = TemporaryDirectory()
        self.addCleanup(d.cleanup)
        p = self.root = Path(d.name)
        rows = {"a.html":"<table><tr><th>组</th><th>名</th></tr><tr><td>1</td><td>A</td></tr></table>",
                "a/t.csv":"组,名\n1,A\n1,B","b/t.csv":"组,名\n2,C","notice.txt":"请核对"}
        for name,body in rows.items():
            (p/name).parent.mkdir(exist_ok=True)
            (p/name).write_text(body,encoding="utf8")
        self.ctx = Context(p,inputs=tuple(p/name for name in rows),destination=p)
        self.s = Session.create(Journal(p/"db"),build(),"多源核对")

    def test_session(self):
        self.s.plan([step("cross_check")])
        self.s.perform(self.ctx)
        r = self.s.s["results"][0]
        self.assertEqual(r["status"],"ok",self.s.private)
        self.assertEqual(r["metrics"]["rows"],3)
        self.assertEqual(len(r["receipt"]["files"]),4)
        from src.desk.intent import evidence_issue
        self.assertEqual(evidence_issue(r),"")
        data = sources(self.ctx)
        self.ctx.inputs = self.ctx.inputs[::-1]
        self.assertEqual(data,sources(self.ctx))
        prepare(self.ctx,data)
        self.assertEqual(self.s.derived.saved,3)
        (self.root/"b/t.csv").unlink()
        with self.assertRaises((OSError,ValueError)):
            sources(self.ctx)

    def test_reuse_after_reopening(self):
        from dataclasses import replace
        from unittest.mock import patch
        self.s.plan([step("cross_check")])
        self.s.perform(self.ctx)
        path = self.root/"notice.txt"
        path.write_text("请重新核对",encoding="utf8")
        s = Session(self.s.db,build(),self.s.db.load(self.s.s["id"]))
        s.plan([step("cross_check")])
        with patch("src.desk.reconcile.workbook",side_effect=AssertionError):
            s.perform(replace(self.ctx,reuse_result=1))
        old,new = s.s["results"]
        self.assertEqual(new["metrics"]["reused"],2)
        for filename in ["明细.xlsx","分组.xlsx"]:
            self.assertEqual(old["receipt"]["files"][filename],new["receipt"]["files"][filename])
        self.assertNotEqual(old["receipt"]["files"]["简报.txt"],new["receipt"]["files"]["简报.txt"])
        (self.root/"a/t.csv").write_text("组,名\n1,新",encoding="utf8")
        s.plan([step("cross_check")])
        s.perform(replace(self.ctx,reuse_result=1))
        self.assertEqual(s.s["results"][-1]["metrics"]["reused"],0)

    def test_missing_notice_then_resume(self):
        from dataclasses import replace
        from src.desk.intent import finish_issue
        self.s.plan([step("cross_tables")])
        self.s.perform(replace(self.ctx,inputs=self.ctx.inputs[:3]))
        row = self.s.s["results"][0]
        self.assertEqual(row["status"],"ok")
        self.assertNotIn("简报.txt",row["receipt"]["files"])
        self.assertTrue(finish_issue(self.s.s,[1]))
        self.assertFalse(finish_issue(dict(self.s.s,goal="三表预核对，不要简报"),[1]))
        s = Session(self.s.db,build(),self.s.db.load(self.s.s["id"]))
        s.plan([step("cross_check")])
        s.perform(replace(self.ctx,reuse_result=1))
        self.assertEqual(s.s["results"][1]["metrics"]["reused"],2)
        self.assertFalse(finish_issue(s.s,[1,2]))

    def interrupted(self):
        from unittest.mock import patch
        self.s.plan([step("cross_check")])
        with patch.object(self.s,"record",side_effect=SystemExit),self.assertRaises(SystemExit):
            self.s.perform(self.ctx)
        db = Journal(self.root/"db")
        return Session(db,build(),db.load(self.s.s["id"]))

    def test_restart_no_replay(self):
        from src.assistant.tasks import Conflict
        s = self.interrupted()
        stale = Session(s.db,build(),s.db.load(s.s["id"]))
        self.assertNotIn("staged",s.payload())
        with self.assertRaises(Conflict):
            s.recover_output()
        s.recover_output(approved=True)
        with self.assertRaises(Conflict):
            stale.recover_output(approved=True)
        self.assertEqual(len(list(self.root.glob("ICT-*"))),1)
        self.assertEqual(len(s.s["results"]),1)
        self.assertFalse(s.s["staged"])
        self.assertEqual(s.file_count(s.s["results"][0]),4)
        s.undo(1)
        self.assertFalse(Path(stale.s["staged"]["root"]).exists())

    def test_partial_refused(self):
        s = self.interrupted()
        (Path(s.s["staged"]["root"])/"简报.txt").write_bytes(b"bad")
        with self.assertRaises(ValueError):
            s.recover_output(approved=True)
        with self.assertRaises(ValueError):
            s.reconcile(True,"忽略")
        self.assertFalse(s.s["results"])
        s.reconcile(False,"记录未完成")
        self.assertEqual(s.s["results"][0]["status"],"unconfirmed")

    def test_false_total(self):
        files,rows = prepare(self.ctx,sources(self.ctx))
        with self.assertRaises(ValueError):
            verify(files["明细.xlsx"],workbook([["组","数量"],["1",999]]),rows)

    def test_graph(self):
        a = Node("a","text")
        b = Node("b","table",(("a","text"),))
        c = Node("c","table",(("b","table"),))
        before = compile_plan([a,b,c])
        self.assertEqual(before,compile_plan([c,b,a]))
        after = compile_plan([a,b,Node("c","table",c.ports,"new")])
        self.assertEqual(diff(before,after),dict(a="保留",b="保留",c="待核对"))
        for nodes in ([b],[a,a],[Node("a","text",(("a","text"),))],[Node("a","table"),b]):
            with self.assertRaises(ValueError):
                compile_plan(nodes)

    def test_quotas(self):
        from unittest.mock import patch
        cache = Derived(limit=1,capacity=3,ttl=10)
        with patch("src.desk.derived.monotonic",return_value=1):
            cache.get("p",1,lambda:b"123")
            cache.get("p",2,lambda:b"23")
            cache.get("p",3,lambda:b"1234")
        with patch("src.desk.derived.monotonic",return_value=12):
            self.assertEqual(cache.get("p",2,lambda:b"4"),b"4")
        self.assertEqual(cache.stats(),dict(entries=1,bytes=1,peak=3,expired=1,saved=0,bypassed=1,evictions=1))

    def test_waiter_can_exit(self):
        from threading import Event
        started,finish = Event(),Event()
        cache = Derived()
        def compute():
            started.set()
            finish.wait(3)
            return b"ok"
        with ThreadPoolExecutor(2) as pool:
            leader = pool.submit(cache.get,"p","k",compute)
            self.assertTrue(started.wait(1))
            try:
                with self.assertRaises(TimeoutError):
                    cache.get("p","k",compute,timeout=.01)
            finally:
                finish.set()
            self.assertEqual(leader.result(),b"ok")

    def test_merge_and_revoke(self):
        cache = Derived()
        fn = Mock(return_value=b"ok")
        with ThreadPoolExecutor(10) as pool:
            self.assertEqual(list(pool.map(lambda _:cache.get("p","k",fn),range(10))),[b"ok"]*10)
        fn.assert_called_once()
        cache.get("q","k",fn)
        self.assertEqual(fn.call_count,2)
        with self.assertRaises(InterruptedError):
            cache.get("r","k",lambda:cache.clear() or b"expired")
        self.assertFalse(cache.rows)
