from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from src.memory_selection import Memory
from src.memory_workflow import MemoryStore, run_turn


class MemoryWorkflowTest(unittest.TestCase):
    def test_store_only_embeds_detail_and_reopens(self):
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

            def model(stage, messages, payload):
                if stage == "title":
                    self.assertEqual(payload["detail"], responses["summarize"]["detail"])
                    self.assertEqual(messages[-1]["content"], responses["answer"]["answer"])
                return responses[stage]

            self.assertEqual(run_turn(prefix, store, model), "我记住了。")
            reopened = MemoryStore(path, embed, embedding_model="test-v1")
            self.assertEqual(reopened.rank("发图画质")[0].title, responses["title"]["title"])
            self.assertEqual(embedded, [responses["summarize"]["detail"], "发图画质"])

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
        self.assertEqual([mid for page in pages for mid in page], list(range(150)))
