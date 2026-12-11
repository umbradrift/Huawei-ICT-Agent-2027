from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from PIL import Image

from src.game_capture import CaptureLibrary
from src.game_conversation import GameCatalog, GameConversation, endpoint_model
from src.game_manuals import GameManuals
from src.memory_selection import Memory
from src.memory_workflow import MemoryStore, ScreenshotEvidence


class ConversationTests(unittest.TestCase):
    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.folder = Path(directory.name)
        bundled = Path(__file__).resolve().parents[1] / "docs" / "game-knowledge"
        self.catalog = GameCatalog(bundled)
        self.manuals = GameManuals(bundled, self.folder / "handbooks")
        self.library = CaptureLibrary(self.folder / "gallery.db")
        self.game = self.catalog.games["cs2"]

    def test_catalog_resolves_games_and_checks_generic_exe_against_path(self):
        self.assertEqual(len(self.catalog.games), 70)
        self.assertEqual(self.catalog.identify("CS2.EXE"), self.game)
        self.assertEqual(self.catalog.identify("YuanShen.exe").game_id, "genshin-impact")
        self.assertIsNone(self.catalog.identify("Client-Win64-Shipping.exe", "D:/Other Game/Client"))
        self.assertEqual(self.catalog.identify(
            "Client-Win64-Shipping.exe", "D:/Wuthering Waves/Game/Client-Win64-Shipping.exe",
        ).name, "鸣潮")
        self.assertIsNone(self.catalog.identify("cs2_launcher.exe"))

    def test_text_turn_loads_only_selected_manual_sections(self):
        calls = []

        def model(stage, prefix, payload, attachment):
            calls.append(stage)
            self.assertIsNone(attachment)
            if stage == "query":
                wanted = next(key for key, v in payload["manual_index"].items()
                              if v["title"] == "容易误解的机制")
                return {"manual_ids": [int(wanted), 999, wanted], "graphics_topics": ["shadows"],
                        "query": "ignored without consent"}
            self.assertEqual([section["title"] for section in payload["manual_sections"]], ["容易误解的机制"])
            self.assertEqual([section["id"] for section in payload["graphics_sections"]], ["decision", "shadows"])
            self.assertEqual(prefix[-1]["content"], "解释这个设置。")
            return {"answer": "这是设置说明。", "should_store_memory": True}

        reply = GameConversation(self.catalog, self.manuals, self.library, model).answer(
            self.game, "cs2", "解释这个设置。",
        )
        self.assertEqual(calls, ["query", "answer"])
        self.assertIn("容易误解的机制", reply.sources)
        self.assertIsNone(reply.memory)

    def test_image_final_only_selected_memory_read_and_draft_deferred(self):
        data = BytesIO()
        Image.new("RGB", (6, 4), "green").save(data, "PNG")
        capture = self.library.save("cs2", "import", data.getvalue())
        evidence = ScreenshotEvidence("cs2", capture)
        store = MemoryStore(self.folder / "memory.db", lambda _: [3, 4], embedding_model="test")
        store.save(Memory("one", "CS2 设置", "用户玩 CS2 时喜欢固定帧率。"))
        stages = []
        decisions = iter([{"action": "expand", "memory_ids": ["1"]}, {"action": "found", "memory_id": "1"}])

        def model(stage, prefix, payload, attachment):
            stages.append(stage)
            if stage != "answer":
                self.assertIsNone(attachment)
            if stage == "query":
                return {"query": "CS2帧率偏好"}
            if stage == "select":
                return next(decisions)
            if stage == "answer":
                self.assertEqual(payload["memory"]["id"], "one")
                self.assertEqual(attachment, ("image/png", data.getvalue()))
                self.assertNotIn("expanded", payload)
                return {"answer": "这张设置图可以结合你的帧率偏好。", "should_store_memory": True}
            if stage == "summarize":
                return {"detail": "用户提供了设置截图。"}
            return {"title": "设置截图"}

        assistant = GameConversation(self.catalog, self.manuals, self.library, model)
        with self.assertRaises(ValueError):
            assistant.answer(self.catalog.games["genshin-impact"], "genshin-impact", "看看", evidence=evidence)
        self.assertEqual(stages, [])
        reply = assistant.answer(self.game, "cs2", "按我的偏好解释这张图。", store=store, evidence=evidence)
        self.assertEqual(stages, ["query", "select", "select", "answer", "summarize", "title"])
        self.assertTrue(reply.memory.title.startswith("CS2"))
        self.assertEqual(reply.evidence, evidence)
        self.assertEqual(len(store.rank("设置")), 1)
        store.save(reply.memory, screenshot=reply.evidence)
        self.assertEqual(store.screenshot_evidence(reply.memory.id), evidence)

    def test_endpoint_adds_image_to_final_prompt_without_mutating_history(self):
        tracked = []

        class FakeEndpoint:
            def post(self, route, **kwargs):
                tracked.append((route, kwargs["messages"]))
                return {"choices": [{"message": {"content": '{"answer":"正常","should_store_memory":false}'}}]}

        adapter = endpoint_model(FakeEndpoint())
        prefix = [{"role": "user", "content": "解释这一张图"}]
        self.assertEqual(adapter("answer", prefix, {}, ("image/png", b"abc"))["answer"], "正常")
        self.assertEqual(tracked[0][0], "/chat/completions")
        self.assertEqual(tracked[0][1][-1]["content"][1]["image_url"]["url"], "data:image/png;base64,YWJj")
        self.assertEqual(len(prefix), 1)
