"""No OS integration, account, credentials or personal files required."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import Mock, patch

from src.assistant.builtin import build
from src.assistant.catalog import Context, Output
from src.assistant.panel import TaskCenter
from src.assistant.tasks import Conflict, Journal, Session, step
from src.desk.intent import summary


class Continuity(unittest.TestCase):
    def test_plan_delta_rebase_and_changed_parent(self):
        from src.desk.intent import plan_delta,compare
        self.task.plan([self.find])
        self.search()
        a = [self.find,step("manifest",source=2),step("doc_stats")]
        b = [a[2],step("find",{"keyword":"报告"},why="描述变化"),step("manifest",source=3)]
        self.assertIn("2. ",compare(self.task,b).splitlines()[0])
        diff = plan_delta(self.task,a,b)
        self.assertEqual(diff.count("调序自"),3)
        b[1]["args"]["keyword"] = "材料"
        diff = plan_delta(self.task,a,b)
        self.assertIn("参数变化",diff)
        self.assertIn("来源或上游变化",diff)
        self.assertIn("移除原 #3",plan_delta(self.task,a,a[:1]))
        self.assertIn("新增",plan_delta(self.task,a,a+[a[0]]))

    def test_cancel_note_retains_pending(self):
        self.task.plan([self.find])
        panel = Mock(catalog=self.task.catalog)
        panel.require.return_value = self.task
        with patch("src.assistant.panel.simpledialog.askstring",return_value="换一个目标"),patch(
                "src.assistant.panel.confirm",return_value=False):
            TaskCenter.note(panel)
        self.assertEqual(self.reopen().s["queue"],[self.find])
        self.assertEqual(self.task.s["notes"],[])

    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.file = self.root / "个人报告.txt"
        self.file.write_bytes(b"contents")
        self.db = Journal(self.root / "session.db")
        self.task = Session.create(self.db, build(), "查找报告再备份")
        self.find = step("find", {"keyword": "报告"})

    def reopen(self):
        return Session(self.db, self.task.catalog, self.db.load(self.task.s["id"]))

    def search(self):
        self.task.perform(Context(self.root, root=self.root))

    def test_empty_search_retains_independent_work(self):
        from src.desk.execution import retry_tail
        from src.desk.dependencies import defer_blocked
        self.task = Session.create(self.db,build(),"查找报告和独立核对网页")
        self.task.plan([step("find",{"keyword":"尚不存在"}),step("manifest",source=1),step("page_text")])
        self.search()
        t = self.reopen()
        self.assertFalse(t.s["queue"])
        self.assertEqual(t.s["results"][0]["status"],"ok")
        self.assertIn("重试",t.s["error"])
        draft = defer_blocked(t,retry_tail(t))
        self.assertEqual([(p["tool"],p["source"]) for p in draft],
                         [("page_text",0),("find",0),("manifest",3)])

    def test_defer_branch_across_restart(self):
        from src.desk.execution import retry_tail
        from src.desk.dependencies import defer_blocked
        self.task = Session.create(self.db,build(),"独立核对网页和文档")
        items = [step("page_text"),step("doc_stats",source=1),
                 step("word_layout"),step("manifest",source=3),step("manifest",source=1)]
        self.task.plan(items,recipe=True)
        self.task.perform(Context(self.root,inputs=(self.root/"missing.html",),destination=self.root))
        t = self.reopen()
        retry = retry_tail(t)
        self.assertEqual([p["source"] for p in retry],[0,2,0,4,2])
        self.assertEqual([p["source"] for p in defer_blocked(t,retry)],[0,2,0,4,4])
        panel = Mock(active=t)
        panel.require.return_value = t
        with patch("src.assistant.panel.select_one",return_value=1),patch("src.assistant.panel.confirm",return_value=True):
            TaskCenter.retry(panel)
        self.assertEqual(len(t.s["results"]),1)
        t.perform(Context(self.root,inputs=(self.file,),destination=self.root))
        t = self.reopen()
        t.perform(Context(self.root,destination=self.root))
        self.assertEqual(t.s["results"][-1]["status"],"ok")
        self.assertEqual(t.s["queue"][0]["tool"],"page_text")
        html = self.root/"missing.html"
        html.write_text("<p>ready</p>")
        for i in range(3):
            t.perform(Context(self.root,inputs=(html,) if not i else (),destination=self.root))
        self.assertEqual([r["status"] for r in t.s["results"]],["failed"]+["ok"]*5)
        self.assertEqual([r["step"]["source"] for r in t.s["results"]],[0,0,2,0,4,4])

    def test_explicit_order_preserved(self):
        from src.desk.execution import retry_tail
        from src.desk.dependencies import defer_blocked
        self.task = Session.create(self.db,build(),"先提取网页正文再统计字数")
        self.task.plan([step("page_text"),step("doc_stats")])
        self.task.record(Output("缺文件",status="missing"))
        self.assertEqual(defer_blocked(self.task,retry_tail(self.task)),[])

    def test_retry_confirmation_and_rebase(self):
        self.task.plan([self.find, step("backup", source=1), step("restore", source=2),
                        step("archives", {"action":"pack"}, source=1)])
        self.search()
        self.assertFalse(self.task.expired_searches())
        self.task.pause()
        t = self.reopen()
        panel = Mock(active=t)
        panel.require.return_value = t
        with patch("src.assistant.panel.confirm", side_effect=[False, True]):
            TaskCenter.retry(panel)
            self.assertEqual(t.s, self.task.s)
            TaskCenter.retry(panel)
        self.assertEqual(t.s["state"], "review")
        self.assertEqual([i["source"] for i in t.s["queue"]], [0, 2, 3, 2])
        self.assertEqual(t.s, self.reopen().s)
        self.assertEqual(len(t.s["results"]), 1)
        self.assertFalse(t.candidates)
        self.assertFalse(t.expired_searches())
        self.assertNotIn(self.file.name, json.dumps(t.s, ensure_ascii=False))
        panel.continuous.set.assert_called_once_with(False)
        with self.assertRaises(ValueError):
            t.refresh_searches()

    def test_two_expired_searches_and_new_references(self):
        save = self.root / "hero.sav"
        save.write_bytes(b"s")
        self.task.plan([self.find, step("locate_game", {"kind":"saves"}),
                        step("backup", source=2), step("backup", source=1),
                        step("restore", source=3)], recipe=True)
        self.search()
        self.search()
        t = self.reopen()
        t.refresh_searches()
        self.assertEqual([(i["tool"],i["source"]) for i in t.s["queue"]],
                         [("locate_game",0), ("backup",3), ("find",0), ("backup",5), ("restore",4)])
        self.assertEqual(t.s["queue"][0]["args"], {"kind":"saves"})

    def test_refreshed_candidates_cannot_reuse_old_choice(self):
        self.task.plan([self.find, step("backup", source=1)])
        self.search()
        t = self.reopen()
        t.refresh_searches()
        other = self.root / "other"
        other.mkdir()
        (other / self.file.name).write_bytes(b"new")
        t.perform(Context(self.root, root=other))
        t.perform(Context(self.root, inputs=(self.file,), destination=self.root))
        self.assertEqual(t.s["results"][-1]["status"], "failed")
        self.assertFalse(list(self.root.glob("ICT-*")))

    def test_recheck_constraints_and_budget_atomically(self):
        self.task.plan([self.find] + [step("backup", source=1)]*39, recipe=True)
        self.search()
        with self.assertRaisesRegex(ValueError, "40"):
            self.reopen().refresh_searches()
        self.assertEqual(self.reopen().s, self.task.s)
        self.task.change("edit", queue=[step("backup", source=1)], denied=["find"])
        with self.assertRaisesRegex(ValueError, "冲突"):
            self.reopen().refresh_searches()
        self.assertEqual(self.reopen().s, self.task.s)

    def test_branch_and_stale_window(self):
        self.task.plan([self.find, step("backup", source=1)])
        self.task.change("studio", branch=dict(when="empty",tool="recover"))
        self.search()
        stale = self.reopen()
        t = self.reopen()
        t.refresh_searches()
        with self.assertRaises(Conflict):
            stale.refresh_searches()
        self.file.unlink()
        t.perform(Context(self.root, root=self.root))
        self.assertEqual([i["tool"] for i in t.s["queue"]], ["recover"])
        self.assertEqual(t.s["state"], "review")

    def test_changed_file_cannot_be_final_evidence(self):
        self.task.plan([step("backup")])
        self.task.perform(Context(self.root, inputs=(self.file,), destination=self.root))
        out = self.task.s["results"][0]["receipt"]
        (Path(out["root"]) / next(iter(out["files"]))).unlink()
        t = self.reopen()
        t.think(lambda _: dict(action="finish", answer="完成", evidence=[1]))
        self.assertEqual(t.s["state"], "ask")
        self.assertEqual(t.s["answer"], "")
        self.assertIn("#1", t.s["question"])
        self.assertIn("无法核验", summary(t))
        self.assertNotIn(str(self.root), json.dumps(t.payload()))

    def test_empty_result_and_unverified_backup(self):
        for item, result in [(self.find,Output("空",metrics={"count":0})),
                             (step("backup"), Output("完成",status="confirmed"))]:
            t = Session.create(self.db, self.task.catalog, "检查结果")
            t.plan([item])
            t.record(result)
            t.decide(dict(action="finish", answer="完成", evidence=[1]))
            self.assertEqual(t.s["state"], "ask")
            self.assertFalse(t.s["refs"])
