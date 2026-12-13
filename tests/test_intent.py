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

    def test_combined_and_new_intents(self):
        for goal,expected in [
            ("帮我整理下载文件夹，三个月以前的安装包单独放，重复文件先给我看看，不要删除，操作之前备份。",
             ["backup","file_manager"]),
            ("不要备份，再整理桌面",["file_manager"]),
            ("整理文件夹，别做备份",["file_manager"]),
            ("帮我压缩图片到500KB",["daily_lab"]),
            ("生成可检索PDF",["daily_lab"]),
            ("我想查一下游戏的长帧对齐",["system_lab"]),
            ("整理项目环境并分析依赖",["app_lab"]),
            ("继续华为比赛那个项目",["projects"])]:
            task = self.make(goal)
            self.assertEqual([p["tool"] for p in propose(task)],expected)
        from src.desk.flows import route
        task = self.make("不联网，查找报告")
        task.change("studio",route="agentarts")
        self.assertEqual(route(task),"offline")

    def test_backup_changed_blocks_handoff(self):
        from src.assistant.outputs import publish
        from src.assistant.catalog import Context
        task = self.make("先备份再整理桌面")
        task.plan(propose(task))
        root = self.db.path.parent
        out = publish(Context(root,destination=root,token="a"*32),{"a.txt":b"ok"},"test")
        task.record(out)
        (Path(out.receipt["root"])/"a.txt").write_bytes(b"changed")
        with self.assertRaises(ValueError):
            task.handoff(lambda key:self.fail("modified backup accepted"))
        self.assertEqual(task.s["state"],"review")

    def test_partial_evidence(self):
        task = self.make("先备份再整理桌面")
        task.plan([step("backup")])
        task.record(Output("完成备份"))
        task.decide({"action":"finish","answer":"完成","evidence":[1]})
        self.assertEqual(task.s["state"],"ask")
