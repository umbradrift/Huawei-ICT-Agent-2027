from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from src.assistant.builtin import build
from src.assistant.catalog import Output
from src.assistant.tasks import Journal, Session, step
from src.desk.intent import without, summary
from src.desk.planning import propose


class Intent(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.db = Journal(Path(temp.name)/"tasks.db")
        self.make = lambda text: Session.create(self.db,build(),text)

    def test_regressions(self):
        for goal,expected in [
            ("只找昨天写的实验报告，别备份，也别解压",["find"]),
            ("游戏掉帧，先别调设置，只看一下后台占用",["processes"]),
            ("帮我把老师发的通知整理成一份提交前检查表",["submit_pack"]),
            ("整理桌面，不要备份",["file_manager"]),
            ("先备份再整理桌面",["backup","file_manager"])]:
            task = self.make(goal)
            plan = propose(task)
            self.assertEqual([p["tool"] for p in plan],expected)
            task.plan(plan)

    def test_approval_and_dependencies(self):
        task = self.make("先备份再整理桌面")
        with self.assertRaises(ValueError):
            task.plan([step("file_manager")])
        task.plan(propose(task))
        self.assertEqual(without(task,0),[])
        task.record(Output("未完成",status="failed"))
        self.assertFalse(propose(task))
        task.note("不要再备份")
        task.change("expand",expanded=["backup"])
        with self.assertRaises(ValueError):
            task.plan([step("backup")],model=True)

    def test_empty_branch(self):
        task = self.make("先查找报告再备份")
        task.plan(propose(task))
        self.assertEqual(task.s["queue"][1]["source"],1)
        task.record(Output("无",metrics={"count":0}))
        self.assertEqual(task.s["queue"],[])
        self.assertIn("未找到目标",summary(task))

    def test_prune_restored(self):
        task = self.make("整理材料")
        task.plan([step("hardware"),step("backup"),step("restore",source=2),step("health")])
        task = Session(self.db,build(),self.db.load(task.s["id"]))
        self.assertEqual(without(task,0)[1]["source"],1)
        self.assertEqual([p["tool"] for p in without(task,1)],["hardware","health"])
