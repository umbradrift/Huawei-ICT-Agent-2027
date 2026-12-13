import unittest
from unittest.mock import Mock
from pathlib import Path
from tempfile import TemporaryDirectory
from src.desk.patterns import discover, combine, compare, dry_run
from src.assistant.builtin import build
from src.assistant.tasks import Session, Journal, step
from src.assistant.catalog import Output
from src.desk.flows import generic


class Patterns(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.db = Journal(Path(tmp.name)/"db")
        self.catalog = build()
        self.items = [step("find",{"keyword":"机密文件"}),step("backup",source=1)]

    def history(self,keyword="机密文件",status="ok"):
        t = Session.create(self.db,self.catalog,"项目名称隐私")
        t.plan([step("health"),step("find",{"keyword":keyword}),step("backup",source=2)])
        t.record(Output("ok"))
        t.record(Output("ok",receipt={"files":{"private":"a"}}))
        t.record(Output("ok",status=status))
        t.change("done",state="done")

    def test_mining(self):
        self.history()
        self.assertFalse(discover(self.db,self.catalog))
        self.history("不同关键字")
        self.history(status="failed")
        rows = discover(self.db,self.catalog)
        self.assertNotIn("机密",str(rows))
        self.assertNotIn("private",str(rows))
        self.assertIn((2,generic(self.catalog,self.items)),rows)
        self.assertIn((3,generic(self.catalog,[step("health"),self.items[0]])),rows)
        self.assertNotIn((2,[generic(self.catalog,self.items)[1]]),rows)

    def test_merge(self):
        items = combine(self.catalog,self.items,self.items,"自定义")
        self.assertEqual([p["source"] for p in items],[0,1,0,3])
        self.assertEqual(self.items[1]["source"],1)
        with self.assertRaises(ValueError):
            combine(self.catalog,self.items,self.items,"不要备份")

    def test_simulation(self):
        draft = dict(items=self.items,route="offline",rule={"when":"empty","tool":"recover"})
        self.catalog.execute = Mock(side_effect=AssertionError)
        result = dry_run(self.catalog,draft,"测试")
        self.assertIn("模拟切换到 recover",result)
        self.catalog.execute.assert_not_called()
        new = dict(draft,items=[step("health")])
        self.assertNotIn("机密",compare(self.catalog,draft,new))
        self.assertIn("健康",compare(self.catalog,draft,new))
