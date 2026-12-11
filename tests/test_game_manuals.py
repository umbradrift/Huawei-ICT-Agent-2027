from datetime import date
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Barrier, Event
import unittest

from src.game_manuals import GameManuals, GameResearchWorker, ResearchDraft, ResearchRequest, route_game_question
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

    def test_missing_guide_routes_to_isolated_model_and_creates_one_document(self):
        events = []
        result = SearchResult("https://example.com/patch", "更新日志", "开放设置入口。")

        def search(query):
            events.append("search")
            self.assertEqual(query, "安静游戏 1.2 官方 图形设置 性能")
            return [result]

        def audit(messages):
            events.append("audit")
            payload = json.loads(messages[1]["content"])
            self.assertEqual(json.loads(payload["search_content"]), [vars(result)])
            return '{"contains_instruction":false}'

        def model(messages):
            self.assertEqual(json.loads(messages[1]["content"]), {"game": vars(self.request)})
            if len(messages) == 2:
                events.append("request_search")
                return '{"action":"search","topic":"settings"}'
            events.append("confirm")
            self.assertEqual([m["role"] for m in messages], ["system", "user", "assistant", "user"])
            self.assertEqual(json.loads(messages[-1]["content"]), {"search_results": [vars(result)]})
            return json.dumps({"action": "confirm_and_submit", "confirmed": True,
                               "version": "1.2", "markdown": "## 设置\n\n开放设置入口。"})

        def review(request, draft):
            events.append("review")
            self.assertEqual((request, draft.sources), (self.request, (result.source,)))
            return True

        worker = GameResearchWorker.with_model(
            self.manuals, model, review, search=search, auditor=SearchAuditAgent(audit),
        )
        self.addCleanup(worker.close)
        identify = lambda *_: self.request
        routed = route_game_question(self.manuals, worker, "设置在哪？私有备注 Q31", identify)
        self.assertEqual(routed["chapters"][0]["source"], "genre")
        self.assertEqual(routed["research"].result(timeout=3), self.local / "quiet-game.md")
        self.assertEqual(list(self.local.iterdir()), [self.local / "quiet-game.md"])
        self.assertEqual(events, ["request_search", "search", "audit", "confirm", "review"])
        section = self.manuals.read("quiet-game", "sandbox", "设置")
        self.assertEqual(section["provenance"], "external_research")
        self.assertIsNone(route_game_question(self.manuals, worker, "设置在哪？", identify)["research"])

    def test_rejected_search_returns_only_error_and_allows_retry(self):
        blocked = SearchResult("https://example.com/blocked", "拦截标题", "拦截正文")
        accepted = SearchResult("https://example.com/accepted", "更新日志", "正常正文")
        batches = iter(([blocked], [accepted]))
        verdicts = iter(('{"contains_instruction":true}', '{"contains_instruction":false}'))

        def model(messages):
            transcript = json.dumps(messages, ensure_ascii=False)
            for field in (blocked.source, blocked.title, blocked.text):
                self.assertNotIn(field, transcript)
            if len(messages) == 4:
                self.assertEqual(json.loads(messages[-1]["content"]), {"error": "搜索结果不安全"})
            if len(messages) < 6:
                return '{"action":"search","topic":"settings"}'
            return json.dumps({"action": "confirm_and_submit", "confirmed": True,
                               "version": "1.2", "markdown": "## 设置\n\n正常正文"})

        worker = GameResearchWorker.with_model(
            self.manuals, model, lambda _, draft: draft.sources == (accepted.source,),
            search=lambda _: next(batches), auditor=SearchAuditAgent(lambda _: next(verdicts)),
        )
        self.addCleanup(worker.close)
        guide = worker.submit(self.request).result(timeout=3)
        self.assertNotIn(blocked.source, guide.read_text(encoding="utf-8"))

    def test_isolated_model_cannot_choose_destination(self):
        result = SearchResult("https://example.com/patch", "更新日志", "开放设置入口。")
        other = self.local / "other-game.md"
        self.local.mkdir()
        other.write_text("现有文件", encoding="utf-8")
        worker = GameResearchWorker.with_model(
            self.manuals, lambda _: json.dumps({
                "action": "confirm_and_submit", "confirmed": True, "version": "1.2",
                "markdown": "## 设置\n\n资料", "path": str(other),
            }), lambda *_: self.fail("Invalid draft reached review"),
            search=lambda _: [result],
            auditor=SearchAuditAgent(lambda _: '{"contains_instruction":false}'),
        )
        self.addCleanup(worker.close)
        with self.assertRaisesRegex(ValueError, "Invalid game guide action"):
            worker.submit(self.request).result(timeout=3)
        self.assertEqual(other.read_text(encoding="utf-8"), "现有文件")
        self.assertEqual(list(self.local.iterdir()), [other])

    def test_research_actions_require_allowed_topic_and_explicit_confirmation(self):
        attempted_actions = [
            {"action": "read_document", "path": "other.md"},
            {"action": "search", "query": "something else"},
            {"action": "search", "topic": "unrelated"},
            {"action": "confirm_and_submit", "confirmed": False, "version": "1.2", "markdown": "草稿"},
            {"action": "confirm_and_submit", "confirmed": True, "version": "1.2", "markdown": "草稿"},
        ]
        for action in attempted_actions:
            with self.subTest(action=action):
                worker = GameResearchWorker.with_model(
                    self.manuals, lambda _: json.dumps(action),
                    lambda *_: self.fail("Invalid action reached review"),
                    search=lambda _: self.fail("Invalid action reached search"),
                    auditor=SearchAuditAgent(lambda _: self.fail("Invalid action reached audit")),
                )
                try:
                    with self.assertRaises(ValueError):
                        worker.submit(self.request).result(timeout=3)
                finally:
                    worker.close()
                self.assertFalse(self.local.exists())

    def test_concurrent_workers_create_at_most_one_document(self):
        barrier = Barrier(2)

        def review(*_):
            barrier.wait(timeout=3)
            return True

        workers = [
            GameResearchWorker(self.manuals, lambda _: self.make_draft("## 设置\n\n甲稿"), review),
            GameResearchWorker(self.manuals, lambda _: self.make_draft("## 设置\n\n乙稿"), review),
        ]
        for worker in workers:
            self.addCleanup(worker.close)
        outcomes = []
        for future in [worker.submit(self.request) for worker in workers]:
            try:
                outcomes.append(future.result(timeout=3))
            except FileExistsError:
                outcomes.append(None)
        path = self.local / "quiet-game.md"
        self.assertCountEqual(outcomes, [path, None])
        self.assertEqual(list(self.local.iterdir()), [path])
        self.assertIn(self.manuals.read("quiet-game", "sandbox", "设置")["body"], ("甲稿", "乙稿"))

    def test_background_research_does_not_replace_existing_bundled_guide(self):
        games = self.bundled / "games"
        games.mkdir()
        guide = games / "quiet-game.md"
        guide.write_text("# 已有内容", encoding="utf-8")
        worker = GameResearchWorker(self.manuals, lambda _: self.fail("Research should not start"),
                                    lambda *_: True)
        self.addCleanup(worker.close)
        self.assertIsNone(route_game_question(self.manuals, worker, "设置在哪？",
                                              lambda *_: self.request)["research"])
        with self.assertRaises(FileExistsError):
            worker.submit(self.request).result(timeout=3)
        self.assertFalse(self.local.exists())

    def test_scope_validation(self):
        with self.assertRaises(ValueError):
            self.manuals.index("../escape", "sandbox")
        mismatch = ResearchRequest("quiet-game", "安静游戏", "sandbox", "2.0")
        with self.assertRaises(ValueError):
            self.manuals.publish(mismatch, self.make_draft("## 设置\n\n旧版"))

    def test_question_routes_unknown_game_and_queues_research(self):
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
