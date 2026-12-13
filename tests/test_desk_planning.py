from pathlib import Path
import tempfile
import threading
import unittest
from types import SimpleNamespace
from unittest.mock import Mock
from src.assistant.builtin import build
from src.assistant.catalog import Context, Output
from src.assistant.tasks import Journal, Session, step
from src.assistant.outputs import publish
from src.desk.planning import parallel, handoff, propose


class Planning(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.s = Session.create(Journal(self.root/"a.db"),build(),"游戏更新后卡顿，备份存档")

    def test_colloquial(self):
        for goal,key in [("下载文件夹整理好","file_manager"),("弹窗什么意思","vision"),
                         ("昨天写的东西找不到","find"),("继续上次项目","takeover")]:
            self.assertIn(key,[c["id"] for c in self.s.catalog.search(goal)["cards"][:2]])

    def test_coordination(self):
        plan = propose(self.s)
        self.assertTrue({"hardware","game_patch","saves"} <= {p["tool"] for p in plan})
        self.s.plan(plan,recipe=True)
        sync = threading.Barrier(3)
        def handler(ctx,**kwargs):
            sync.wait(4)
            return Output("checked")
        for item in plan[:3]:
            self.s.catalog.handlers[item["tool"]] = handler
        with self.assertRaises(ValueError):
            parallel(self.s,Context(self.root))
        parallel(self.s,Context(self.root),approved=True)
        self.assertEqual([r["step"] for r in self.s.s["results"]],plan[:3])
        self.assertEqual(self.s.s["queue"],plan[3:])

    def test_recover(self):
        self.s.plan([step("hardware")])
        self.s.record(Output("missing",status="missing"))
        self.assertEqual(propose(self.s)[0]["tool"],"checkup")
        self.s.change("limit",calls=1)
        model = Mock(return_value=dict(action="search",query="test",group="",page=0))
        self.s.think(model)
        self.assertEqual(model.call_count,1)
        self.assertEqual(self.s.s["state"],"paused")

    def test_callback(self):
        self.s.plan([step("word"),step("backup",source=1)])
        panel = self.s.handoff(lambda key:SimpleNamespace(publish_callback=None))
        handoff(panel,self.s,Mock())
        once = panel.publish_callback
        out = publish(Context(self.root,token="1"*32,destination=self.root),{"x.txt":b"x"},"ok")
        once(out)
        once(out)
        self.assertEqual(len(self.s.s["results"]),1)
        self.assertEqual(self.s.s["state"],"review")

    def test_agents_can_only_propose_scoped_steps(self):
        from src.desk.team import briefs,collaborate
        requests = briefs(self.s,["system","files","game"])
        barrier = threading.Barrier(3)
        def agent(request):
            barrier.wait(3)
            if request["group"]=="files":
                return {"action":"plan","steps":[step("hardware")]}
            tool = next(m for m in request["manuals"] if not m["args"])
            return {"action":"plan","steps":[step(tool["id"])]}
        collaborate(self.s,requests,agent,"test",lambda:False,approved=True)
        self.assertEqual(self.s.s["state"],"review")
        self.assertEqual(len(self.s.s["queue"]),2)
        self.assertFalse(self.s.s["results"])
        self.assertIn("files",self.s.s["error"])
        self.assertEqual(self.s.s["decisions"],3)

    def test_team_limits(self):
        from src.desk.team import briefs,collaborate
        requests = briefs(self.s,["game","files"])
        invoke = Mock()
        with self.assertRaises(ValueError):
            collaborate(self.s,requests,invoke,"test",lambda:False)
        self.s.note("更改计划")
        with self.assertRaises(ValueError):
            collaborate(self.s,requests,invoke,"test",lambda:False,approved=True)
        self.s.change("limit",calls=1)
        with self.assertRaises(ValueError):
            briefs(self.s,["game","files"])
        invoke.assert_not_called()

    def test_opt_in_replan_never_retries(self):
        self.s.change("limit",recovery=1)
        self.s.plan([step("hardware"),step("backup")])
        self.s.record(Output("failed",status="failed"))
        self.assertEqual(self.s.s["state"],"review")
        self.assertEqual(self.s.s["queue"][0]["tool"],"checkup")
        self.assertEqual(len(self.s.s["results"]),1)
