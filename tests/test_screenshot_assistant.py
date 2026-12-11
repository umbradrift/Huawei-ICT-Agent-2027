from base64 import b64decode
from contextlib import closing
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from io import BytesIO
import json
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
from threading import Thread
import unittest

from PIL import Image

from src.game_capture import CaptureLibrary
from src.memory_selection import Memory
from src.memory_workflow import MemoryStore, ScreenshotEvidence, read_screenshot_evidence
from src.screenshot_assistant import Endpoint, ScreenshotAssistant, ScreenshotDraft


class ScreenshotTests(unittest.TestCase):
    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.library = CaptureLibrary(Path(directory.name) / "captures.sqlite3")
        self.memory_path = Path(directory.name) / "memory.sqlite3"
        encoded = BytesIO()
        Image.new("RGB", (8, 6), "blue").save(encoded, "PNG")
        self.image = encoded.getvalue()
        self.capture_id = self.library.save("cs2", "import", self.image)

    def test_question_sends_selected_image_and_leaves_memory_unwritten(self):
        requests = []
        self.library.save("other", "import", self.image)

        def answer(*args):
            requests.append(args)
            return "图片中能看到蓝色区域。"

        assistant = ScreenshotAssistant(self.library, answer)
        self.assertIn("蓝色", assistant.ask("cs2", self.capture_id, "我看到了什么？"))
        instruction, question, mime, image = requests[0]
        self.assertIn("证据", instruction)
        self.assertIn("cs2", question)
        self.assertEqual((mime, image), ("image/png", self.image))
        self.assertFalse(self.memory_path.exists())
        with self.assertRaises(ValueError):
            assistant.ask("other", self.capture_id, "看看这张图")
        self.assertEqual(len(requests), 1)

    def test_review_then_write_and_reopen_evidence_in_shared_memory_database(self):
        store = MemoryStore(self.memory_path, lambda text: [1, 0], embedding_model="example")
        store.save(Memory("old", "已有记忆", "已有详述"))
        assistant = ScreenshotAssistant(
            self.library, lambda *_: '{"title":"装备配置","detail":"用户补充：这是练习用的配置。"}',
        )
        draft = assistant.draft("cs2", self.capture_id, "这是练习用的配置")
        self.assertEqual(len(store.rank("练习")), 1)
        memory_id = assistant.save(draft, store)
        reopened = MemoryStore(self.memory_path, lambda text: [1, 0], embedding_model="example")
        self.assertEqual({item.id for item in reopened.rank("练习")}, {"old", memory_id})
        self.assertIsNone(read_screenshot_evidence(self.memory_path, "old"))
        evidence = reopened.screenshot_evidence(memory_id)
        self.assertEqual(evidence, ScreenshotEvidence("cs2", self.capture_id))
        self.assertEqual(self.library.get(evidence.game_id, evidence.capture_id)["image"], self.image)

    def test_invalid_draft_or_unknown_evidence_cannot_be_saved(self):
        assistant = ScreenshotAssistant(self.library, lambda *_: '{"title":"缺少详述"}')
        with self.assertRaises(ValueError):
            assistant.draft("cs2", self.capture_id)
        forged = ScreenshotDraft(ScreenshotEvidence("other", self.capture_id), "标题", "详述")
        with self.assertRaises(ValueError):
            assistant.save(forged, None)
        self.assertFalse(self.memory_path.exists())

    def test_memory_transaction_rolls_back_if_link_cannot_be_saved(self):
        store = MemoryStore(self.memory_path, lambda text: [1, 0], embedding_model="example")
        with closing(sqlite3.connect(self.memory_path)) as db, db:
            db.execute("CREATE TABLE memory_screenshots (unexpected_column TEXT)")
        with self.assertRaises(sqlite3.OperationalError):
            store.save(Memory("new", "截图", "详述"), screenshot=ScreenshotEvidence("cs2", self.capture_id))
        self.assertEqual(store.rank("截图"), [])

    def test_local_http_vision_and_embedding_payloads_are_separate(self):
        requests = []

        class FakeModel(BaseHTTPRequestHandler):
            def log_message(self, *_):
                pass

            def do_POST(self):
                request = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
                requests.append((self.path, request))
                if self.path.endswith("/embeddings"):
                    result = {"data": [{"embedding": [1, 0]}]}
                else:
                    result = {"choices": [{"message": {"content": "测试回答"}}]}
                self.send_response(200)
                self.end_headers()
                self.wfile.write(json.dumps(result).encode())

        with ThreadingHTTPServer(("127.0.0.1", 0), FakeModel) as server:
            background = Thread(target=server.serve_forever, args=(0.01,), daemon=True)
            background.start()
            endpoint = Endpoint(f"http://127.0.0.1:{server.server_port}/v1", "mock", "")
            try:
                assistant = ScreenshotAssistant(self.library, endpoint.vision)
                self.assertEqual(assistant.ask("cs2", self.capture_id, "测试问题"), "测试回答")
                self.assertEqual(endpoint.embed("仅文字"), [1, 0])
            finally:
                server.shutdown()
                background.join()

        vision_path, vision = requests[0]
        embedding_path, embedding = requests[1]
        self.assertEqual((vision_path, embedding_path), ("/v1/chat/completions", "/v1/embeddings"))
        image_url = vision["messages"][1]["content"][1]["image_url"]["url"]
        self.assertEqual(b64decode(image_url.split(",", 1)[1]), self.image)
        self.assertEqual(embedding, {"model": "mock", "input": "仅文字"})
