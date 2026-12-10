from pathlib import Path
from tempfile import TemporaryDirectory
import sqlite3
import unittest

from src.memory_selection import Memory, WRITE_RULES
from src.memory_workflow import MemoryStore, run_turn


class MemoryWorkflowTest(unittest.TestCase):
    def test_store_persists_both_embeddings_and_reopens(self):
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "memory.db"
            embedded = []

            def embed(text):
                embedded.append(text)
                return [1, 0]

            store = MemoryStore(path, embed, embedding_model="test-v1")
            prefix = [{"role": "user", "content": "以后发图用原图"}]
            responses = {
                "query": {"query": None},
                "answer": {"answer": "我记住了。", "should_store_memory": True},
                "summarize": {"detail": "用户希望发图时保留原始分辨率。"},
                "title": {"title": "发图偏好｜用途：分享｜画质：保留原图"},
            }

            write_messages = []

            def model(stage, messages, payload):
                if stage in ("summarize", "title"):
                    write_messages.append(messages)
                    self.assertNotIn("rules", payload)
                if stage == "title":
                    self.assertEqual(payload["detail"], responses["summarize"]["detail"])
                    self.assertEqual(messages, prefix + [
                        {"role": "assistant", "content": responses["answer"]["answer"]},
                        {"role": "user", "content": WRITE_RULES},
                    ])
                return responses[stage]

            self.assertEqual(run_turn(prefix, store, model), "我记住了。")
            self.assertEqual(write_messages[0], write_messages[1])
            self.assertEqual(prefix, [{"role": "user", "content": "以后发图用原图"}])
            reopened = MemoryStore(path, embed, embedding_model="test-v1")
            self.assertEqual(reopened.rank("发图画质")[0].title, responses["title"]["title"])
            self.assertEqual(embedded, [responses["summarize"]["detail"],
                                        responses["title"]["title"], "发图画质"])
            with sqlite3.connect(path) as db:
                self.assertEqual(db.execute("SELECT title_vector FROM memories").fetchone(),
                                 ("[1.0, 0.0]",))

    def test_legacy_title_backfill_and_hybrid_default(self):
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "memory.db"
            with sqlite3.connect(path) as db:
                db.execute("""CREATE TABLE memories (
                    id TEXT PRIMARY KEY, title TEXT NOT NULL, detail TEXT NOT NULL,
                    embedding_model TEXT NOT NULL, vector TEXT NOT NULL
                )""")
                db.executemany("INSERT INTO memories VALUES (?, ?, ?, ?, ?)", [
                    ("anchor", "锚点标题", "锚点详述", "test", "[1.0, 0.0]"),
                    ("body", "候选一", "详述一", "test", "[1.0, 0.0]"),
                    ("related", "候选二", "详述二", "test", "[0.8, 0.6]"),
                ])
            embedded = []

            def embed(text):
                embedded.append(text)
                return [1, 0] if text == "查询" else [0, 1]

            store = MemoryStore(path, embed, embedding_model="test")
            self.assertEqual([m.id for m in store.rank("查询")], ["anchor", "body", "related"])
            self.assertEqual(store.related("anchor", "detail")[0].id, "body")
            self.assertEqual(embedded, ["查询"])
            self.assertEqual(store.related("anchor")[0].id, "related")
            reopened = MemoryStore(path, embed, embedding_model="test")
            self.assertEqual(reopened.related("anchor")[0].id, "related")
            self.assertEqual(embedded, ["查询", "锚点标题"])
            with sqlite3.connect(path) as db:
                self.assertEqual(db.execute(
                    "SELECT id FROM memories WHERE title_vector IS NOT NULL"
                ).fetchall(), [("anchor",)])

    def test_large_library_stops_at_half_and_does_not_write(self):
        class Store:
            def rank(self, query):
                return [Memory(str(i), f"标题{i}", f"详述{i}") for i in range(300)]

        pages = []
        prefix = [{"role": "user", "content": "那件事是哪天？"}]

        def model(stage, messages, payload):
            self.assertEqual(messages, prefix)
            if stage == "query":
                return {"query": "事项发生时间"}
            if stage == "select":
                self.assertNotIn("expanded", payload)
                pages.append([int(m["id"]) for m in payload["candidates"]])
                return {"action": "next_page"}
            self.assertEqual(stage, "answer")
            self.assertEqual(payload["status"], "not_found")
            self.assertNotIn("candidates", payload)
            return {"answer": "你指哪件事？", "should_store_memory": False}

        self.assertEqual(run_turn(prefix, Store(), model), "你指哪件事？")
        self.assertEqual([len(page) for page in pages], [30] * 5)
        self.assertEqual([mid for page in pages for mid in page], list(range(1, 151)))
