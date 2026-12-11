from datetime import date, datetime, timezone
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import Mock

from src.browser_task import BrowserTaskResult
from src.game_capture import CaptureLibrary
from src.game_conversation import GameCatalog, GameConversation, GameIdentity
from src.game_manuals import GameManuals, ResearchDraft, ResearchRequest
from src.game_online import GameOnline, GameSourceCatalog
from src.search_audit import SearchAuditAgent, SearchResult


class GameOnlineTests(unittest.TestCase):
    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.folder = Path(directory.name)
        self.bundle = Path(__file__).resolve().parents[1] / "docs" / "game-knowledge"
        self.games = GameCatalog(self.bundle)
        self.sources = GameSourceCatalog(self.bundle / "source-handbook.md")
        self.manuals = GameManuals(self.bundle, self.folder / "manuals")
        self.auditor = SearchAuditAgent(lambda _: '{"contains_instruction":false}')
        self.genshin = self.games.games["genshin-impact"]

    def test_catalog_covers_every_bundled_game_and_marks_theory_calculators(self):
        self.assertEqual(len(self.games.games), 70)
        self.assertTrue(all(len(self.sources.entries(slug)) >= 2 for slug in self.games.games))
        for game, host in [("genshin-impact", "https://gcsim.app/"),
                           ("wuthering-waves", "https://www.wutheringtools.com/")]:
            self.assertTrue(any(item.url == host and item.mode == "browser"
                                for item in self.sources.entries(game)))

    def test_scoped_search_archive_is_cited_and_deduplicated(self):
        source = self.sources.entries("genshin-impact")[0]
        actual = source.url + "/123"
        search = Mock(return_value=[SearchResult(actual, "公告", "补丁公告示例"),
                                    SearchResult("https://unrelated.com", "旁路", "不得使用")])
        checked = datetime(2026, 12, 11, tzinfo=timezone.utc)
        online = GameOnline(self.sources, self.manuals, self.auditor, search=search, clock=lambda: checked)
        plan = {"topic": "patches", "source_ids": [source.id]}
        for _ in range(2):
            result = online.lookup(self.genshin, plan, "用户私有路径", save_updates=True)
            self.assertTrue(result["archived"])
            self.assertEqual([record["url"] for record in result["records"]], [actual])
        self.assertIn("site:genshin.hoyoverse.com", search.call_args.args[0])
        self.assertNotIn("用户私有路径", search.call_args.args[0])
        index = self.manuals.index("genshin-impact", "character-rpg")
        updates = [row for row in index if row["source"].startswith("update:")]
        self.assertEqual(len(updates), 1)
        chapter = self.manuals.read("genshin-impact", "character-rpg", updates[0]["chapters"][0])
        self.assertEqual(chapter["provenance"], "external_research")
        self.assertIn(actual, chapter["body"])
        self.assertTrue(self.manuals.has_manual("genshin-impact"))

    def test_calculator_receives_only_literals_from_the_current_question(self):
        source = next(item for item in self.sources.entries("genshin-impact") if item.name.startswith("gcsim 团队"))
        simulated = BrowserTaskResult("测试结果", (source.url,), 2,
                                      ({"url": source.url, "text": "DPS 1234"},))
        browse = Mock(return_value=simulated)
        online = GameOnline(self.sources, self.manuals, self.auditor, browse=browse)
        result = online.lookup(self.genshin, {"topic": "calculator", "source_ids": [source.id],
                               "parameters": {"角色": "芙宁娜", "攻击力": "9999", "账号": "公开字段"}},
                               "只试芙宁娜；公开字段", save_updates=True)
        browse.assert_called_once_with(source, self.genshin.name, "calculator", {"角色": "芙宁娜"})
        self.assertEqual(result["records"][0]["excerpts"], simulated.excerpts)
        self.assertFalse(result["archived"])
        browse.reset_mock()
        self.assertEqual(online.lookup(self.genshin, {"topic": "calculator", "source_ids": ["99"]})["status"],
                         "invalid_source")
        browse.assert_not_called()

    def test_cold_guide_published_sources_feed_future_lookups(self):
        identity = GameIdentity("local-example", "示例游戏", "action-rpg")
        request = ResearchRequest(identity.game_id, identity.name, identity.genre_id)
        draft = ResearchDraft(identity.game_id, "1.0", date(2026, 12, 11),
                              ("https://official.example.org/news",), "## 机制\n\n示例正文")
        self.manuals.publish_new(request, draft)
        learned = self.sources.entries(identity.game_id, self.manuals)
        self.assertEqual([source.url for source in learned], list(draft.sources))
        self.assertEqual(learned[0].mode, "search")

    def test_conversation_fetches_selected_sources_and_attaches_public_evidence(self):
        source = self.sources.entries("genshin-impact")[0]
        search = Mock(return_value=[SearchResult(source.url, "官方", "活动公告，发布日期待查")])
        online = GameOnline(self.sources, self.manuals, self.auditor, search=search)
        library = CaptureLibrary(self.folder / "captures.sqlite3")

        def model(stage, prefix, payload, image):
            if stage == "query":
                return {"online": {"topic": "events", "source_ids": [source.id]}}
            self.assertEqual(payload["online_evidence"]["records"][0]["url"], source.url)
            return {"answer": "找到公开活动说明，发布日期待核对。" }

        reply = GameConversation(self.games, self.manuals, library, model,
                                 sources=self.sources, online=online).answer(
            self.genshin, self.genshin.game_id, "最近活动是什么？",
        )
        self.assertIn(source.url, reply.sources)
        search.assert_called_once()
