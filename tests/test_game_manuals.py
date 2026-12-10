from datetime import date
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Event
import unittest

from src.game_manuals import GameManuals, GameResearchWorker, ResearchDraft, ResearchRequest
from src.search_audit import SearchAuditAgent, SearchAuditRejected, SearchResult


class GameManualTest(unittest.TestCase):
    def setUp(self):
        temporary = TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        root = Path(temporary.name)
        self.bundled = root / "bundled"
        self.local = root / "local"
        (self.bundled / "genres").mkdir(parents=True)
        (self.bundled / "genres" / "sandbox.md").write_text(
            "# 沙盒\n\n## 设置\n\n通用设置。\n\n## 界面\n\n通用界面。", encoding="utf-8")
        self.manuals = GameManuals(self.bundled, self.local)
        self.request = ResearchRequest("quiet-game", "安静游戏", "sandbox", "1.2")

    def make_draft(self, text):
        return ResearchDraft("quiet-game", "1.2", date(2026, 12, 10),
                             ("https://example.com/patch",), text)

    def test_on_demand_precedence_and_history(self):
        self.assertEqual(self.manuals.read("quiet-game", "sandbox", "设置")["source"], "genre")
        self.manuals.publish(self.request, self.make_draft("## 设置\n\n第一稿"))
        section = self.manuals.read("quiet-game", "sandbox", "设置")
        self.assertEqual((section["source"], section["body"]), ("local", "第一稿"))
        self.assertEqual(self.manuals.read("quiet-game", "sandbox", "界面")["source"], "genre")
        self.manuals.publish(self.request, self.make_draft("## 设置\n\n第二稿"))
        history = list((self.local / "history" / "quiet-game").glob("*.md"))
        self.assertEqual(len(history), 1)
        self.assertIn("第一稿", history[0].read_text(encoding="utf-8"))

    def test_reference_tables_are_separate_chapters(self):
        references = self.bundled / "reference" / "quiet-game"
        references.mkdir(parents=True)
        (references / "settings.md").write_text(
            "# 附录\n\n## 图像\n\n只读本节。", encoding="utf-8")
        self.assertEqual(
            self.manuals.index("quiet-game", "sandbox")[0],
            {"source": "reference:settings", "chapters": ["图像"]},
        )
        self.assertEqual(self.manuals.read("quiet-game", "sandbox", "图像")["body"], "只读本节。")

    def test_duplicate_background_request_and_failed_review(self):
        gate = Event()
        self.addCleanup(gate.set)

        def research(_):
            self.assertTrue(gate.wait(3))
            return self.make_draft("## 设置\n\n不可发布")

        worker = GameResearchWorker(self.manuals, research, lambda *_: False)
        self.addCleanup(worker.close)
        pending = worker.submit(self.request)
        try:
            self.assertIs(pending, worker.submit(self.request))
        finally:
            gate.set()
        with self.assertRaisesRegex(ValueError, "review"):
            pending.result(timeout=3)
        self.assertFalse((self.local / "quiet-game.md").exists())

    def test_background_research_publishes_new_manual(self):
        seen = []

        def research(request):
            seen.append(request)
            return self.make_draft("## 设置\n\n已按当前版本核验。")

        worker = GameResearchWorker(self.manuals, research, lambda *_: True)
        self.addCleanup(worker.close)
        self.assertEqual(worker.submit(self.request).result(timeout=3), self.local / "quiet-game.md")
        self.assertEqual(seen, [self.request])
        self.assertEqual(self.manuals.index("quiet-game", "sandbox")[0]["source"], "local")
        self.assertIn("已按当前版本核验", self.manuals.read("quiet-game", "sandbox", "设置")["body"])

    def test_network_research_checks_results_before_drafting(self):
        drafted = []
        reviewed = []
        result = SearchResult("https://example.com/patch", "更新日志", "版本 1.2。")

        def research(_, search):
            drafted.extend(search("公开游戏更新"))
            return self.make_draft("## 设置\n\n版本 1.2。")

        def review(*_):
            reviewed.append(True)
            return True

        for flag in ("true", "false"):
            worker = GameResearchWorker.with_search(
                self.manuals, research, review, search=lambda _: [result],
                auditor=SearchAuditAgent(lambda _: '{"contains_instruction":' + flag + '}'),
            )
            with self.subTest(flag=flag):
                try:
                    pending = worker.submit(self.request)
                    if flag == "true":
                        with self.assertRaises(SearchAuditRejected):
                            pending.result(timeout=3)
                        self.assertEqual((drafted, reviewed), ([], []))
                        self.assertFalse((self.local / "quiet-game.md").exists())
                    else:
                        self.assertEqual(pending.result(timeout=3), self.local / "quiet-game.md")
                        self.assertEqual((drafted, reviewed), ([result], [True]))
                finally:
                    worker.close()

    def test_scope_validation(self):
        with self.assertRaises(ValueError):
            self.manuals.index("../escape", "sandbox")
        mismatch = ResearchRequest("quiet-game", "安静游戏", "sandbox", "2.0")
        with self.assertRaises(ValueError):
            self.manuals.publish(mismatch, self.make_draft("## 设置\n\n旧版"))

    def test_question_routes_unknown_game_and_queues_research(self):
        from src.game_manuals import route_game_question

        class Worker:
            def submit(self, request):
                return request.game_id

        result = route_game_question(
            self.manuals, Worker(), "这个游戏怎么造东西？",
            lambda question, hint: hint, process_name=r"C:\\Games\\quiet.exe",
            verify_process=lambda name: self.request if name == "quiet.exe" else None,
        )
        self.assertEqual(result["research"], "quiet-game")
        self.assertEqual(result["chapters"][0]["source"], "genre")
        self.manuals.publish(self.request, self.make_draft("## 设置\n\n已核验"))
        result = route_game_question(self.manuals, Worker(), "安静游戏怎么设置？",
                                     lambda *_: self.request)
        self.assertIsNone(result["research"])
        self.assertEqual(result["chapters"][0]["source"], "local")
