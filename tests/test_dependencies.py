from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from src.assistant.builtin import build
from src.assistant.catalog import Context, Output
from src.assistant.tasks import Session, Journal, step
from src.desk.dependencies import graph, ledger
from src.desk.planning import parallel
from src.desk.execution import retry_tail


class GraphTests(unittest.TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.s = Session.create(Journal(self.root/"db"),build(),"检查硬件和健康，备份文件")
        self.items = [step("hardware"),step("health"),step("backup"),step("backup",source=3)]

    def test_edges(self):
        waves = graph(self.s,self.items)
        self.assertEqual([len(w) for w in waves],[2,1,1])
        self.assertEqual(waves[1][0].after,(1,2))
        self.assertEqual(waves[2][0].after,(3,))
        self.items[2]["source"] = 4
        with self.assertRaises(ValueError):
            graph(self.s,self.items)

    def test_strict(self):
        self.s.note("先看硬件再看健康")
        self.s.plan(self.items)
        self.assertEqual(len(graph(self.s,self.items)),4)
        with self.assertRaises(ValueError):
            parallel(self.s,Context(self.root),approved=True)
        self.assertEqual(self.s.s["state"],"review")

    def test_partial_restart(self):
        s = self.s
        s.plan(self.items)
        s.catalog.handlers["hardware"] = lambda ctx:Output("没有硬件数据",status="missing")
        s.catalog.handlers["health"] = lambda ctx:Output("可用")
        parallel(s,Context(self.root),approved=True)
        fresh = Session(s.db,s.catalog,s.db.load(s.s["id"]))
        self.assertIn("重试",ledger(fresh))
        items = retry_tail(fresh)
        self.assertEqual([p["tool"] for p in items],["hardware","backup","backup"])
        self.assertEqual(items[-1]["source"],4)
        fresh.plan(items)
        self.assertFalse(fresh.s["retry_rebased"])
        fresh.record(Output("失败",status="failed"))
        self.assertEqual(retry_tail(fresh)[-1]["source"],5)
