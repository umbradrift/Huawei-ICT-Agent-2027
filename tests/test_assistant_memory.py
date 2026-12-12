from contextlib import closing
import json
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
import time
import unittest

from src import memory_history as history
from src.assistant.builtin import build
from src.assistant.catalog import Context
from src.assistant.tasks import Session, Journal, step
from src.memory_workflow import Memory, ScreenshotEvidence


class KnowledgeTests(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.path = self.root/"knowledge.sqlite3"
        self.store = history.local_store(self.path)

    def save(self, title, detail, kind="fact", **kwargs):
        return history.store_version(self.store, kind, kwargs.pop("topic", ""), title, detail, **kwargs)

    def test_migrate_previous_db_and_vector_space(self):
        path = self.root/"legacy.db"
        with closing(sqlite3.connect(path)) as db, db:
            db.execute("CREATE TABLE memories(id TEXT PRIMARY KEY,title,detail,embedding_model,vector)")
            db.execute("INSERT INTO memories VALUES('x','旧标题','保留','previous','[1]')")
        store = history.local_store(path)
        self.assertEqual(history.entries(path)[0]["kind"], "event")
        self.assertFalse(store.rank("旧标题"))
        self.assertEqual(history.linked(path, ["x"])[0]["detail"], "保留")

    def test_kinds_conflicts_and_atomic_merge(self):
        old = self.save("显卡", "旧显卡", topic="PC 显卡")
        other = self.save("型号", "旧型号")
        for title, detail, topic in [("新显卡", "其他", "pc显卡"), ("显 卡", "其他", ""),
                                     ("新显卡", "旧 显卡", "")]:
            self.assertTrue(history.conflicts(self.path, "fact", topic, title, detail))
            with self.assertRaises(ValueError):
                self.save(title, detail, topic=topic)
        with self.assertRaises(ValueError):
            self.save("冲突", "内容", previous=[old, "missing"])
        self.assertEqual(len(history.entries(self.path)), 2)
        current = self.save("显卡", "新型号", topic="pc显卡", previous=[old, other])
        self.assertEqual([r.id for r in self.store.rank("显卡")], [current])
        older = [r for r in history.entries(self.path, True) if r["state"] == "superseded"]
        self.assertEqual([r["replaced_by"] for r in older], [current, current])
        with self.assertRaises(KeyError):
            self.store.related(old)
        for kind in ["event","preference","procedure","failure"]:
            self.save(kind, kind+"内容", kind)
        self.assertEqual(set(history.KINDS), {r["kind"] for r in history.entries(self.path)})

    def test_expiry_invalidation_and_linking(self):
        active = self.save("显示器", "之前的显示器", expires=int(time.time())+600)
        with self.assertRaises(ValueError):
            self.save("过去", "已过期", expires=1)
        with closing(sqlite3.connect(self.path)) as db, db:
            db.execute("UPDATE memory_meta SET expires=1")
        self.assertFalse(history.entries(self.path))
        self.assertFalse(self.store.rank("显示器"))
        self.assertEqual(history.entries(self.path, True)[0]["state"], "expired")
        with self.assertRaises(ValueError):
            history.linked(self.path, [active])
        new = self.save("显示器", "另一台显示器")
        self.assertEqual(history.linked(self.path, [new])[0]["detail"], "另一台显示器")
        history.invalidate(self.path, [new])
        with self.assertRaises(ValueError):
            history.feedback(self.path, new, "test", True)
        self.assertFalse(history.suggest(self.path, "显示器"))

    def test_delete_removes_attachments_and_votes(self):
        self.store.save(Memory("a","截图","一次事件"), screenshot=ScreenshotEvidence("demo", "image"))
        history.feedback(self.path,"a","task",True)
        with closing(sqlite3.connect(self.path)) as db, db:
            history.purge(db,"a")
            for table in ["memories", "memory_meta", "memory_feedback", "memory_screenshots"]:
                self.assertEqual(db.execute("SELECT COUNT(*) FROM "+table).fetchone()[0], 0)

    def test_prioritize_successes_and_count_once(self):
        a = self.save("图像转换一","图像转换到 PNG","procedure", baseline=5)
        b = self.save("图像转换二","图像转换到 JPEG","procedure")
        self.assertTrue(history.feedback(self.path, a, "task", True, 2))
        self.assertFalse(history.feedback(self.path, a, "task", False))
        history.feedback(self.path, b, "task", False)
        best = history.suggest(self.path, "图像转换")[0]
        self.assertEqual(best["id"], a)
        self.assertEqual((best["saved"], best["uses"], best["wins"]), (3,1,1))
        self.assertIn("累计少用 3", history.statistics(best))

    def test_learn_only_with_confirmation(self):
        db, c = Journal(self.root/"tasks.db"), build()
        for i in range(2):
            s = Session.create(db,c,"整理剪贴板")
            s.plan([step("clipboard",{"action":"unique"})])
            s.perform(Context(self.root,text="private text"))
            s.close()
            self.assertEqual(len(history.frequent(db)), i)
        self.assertFalse(history.entries(self.path))
        kind, detail, recipe = history.task_lesson(s.s, c)
        self.assertEqual(kind, "procedure")
        self.assertNotIn("private text", detail+json.dumps(recipe))
        self.save("整理", detail, kind, recipe=recipe)
        saved = history.entries(self.path)[0]
        new = Session.create(db,c,"整理")
        new.plan([step(**item) for item in json.loads(saved["recipe"])], recipe=True)
        self.assertEqual(new.s["state"], "review")
        new.reject("调整")
        new.close()
        kind, _, recipe = history.task_lesson(new.s, c)
        self.assertEqual((kind,recipe),("failure",[]))

    def test_usage_is_not_a_success_or_failure(self):
        a = self.save("步骤","经验内容","procedure",recipe=[dict(tool="developer",args={})]*2)
        for _ in range(2):
            history.mark_used(self.path,[a],"test-run")
        row, = history.entries(self.path)
        self.assertEqual((row["uses"],row["ratings"],row["wins"]), (1,0,0))
        self.assertTrue(history.feedback(self.path,a,"test-run",True,steps=1))
        row, = history.entries(self.path)
        self.assertEqual((row["uses"],row["ratings"],row["wins"],row["saved_steps"]), (1,1,1,1))
        self.assertFalse(history.feedback(self.path,a,"test-run",False))

    def test_specialist_preferences_from_local_records(self):
        from uuid import uuid4
        from src.folder_draft import FolderDraft
        from src.software_inventory import App, SoftwareLog
        log = SoftwareLog(self.root/"software.sqlite3")
        log.record([App(str(i),str(i),location="D:/private/app"+str(i)) for i in range(2)])
        drafts = self.root/"drafts"
        drafts.mkdir()
        for i in range(2):
            root = self.root/str(i)
            root.mkdir()
            (root/"private.txt").write_text("private")
            draft = FolderDraft.capture(root,drafts/(uuid4().hex+".sqlite3"))
            draft.stage_moves([dict(source="private.txt",target="文档/private.txt")])
            draft.apply(draft.preview()["revision"])
        items = history.specialist_preferences(self.root)
        self.assertEqual(len(items),2)
        self.assertNotIn("private",str(items))
        self.assertIn("D:",str(items))
        self.assertIn("文档",str(items))
        draft.rollback(draft.preview()["revision"])
        self.assertEqual(len(history.specialist_preferences(self.root)),1)
        self.assertEqual(history.entries(self.path),[])
