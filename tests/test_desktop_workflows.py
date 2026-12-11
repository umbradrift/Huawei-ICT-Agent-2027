import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from src.file_desktop_task import DesktopFileAgent, desktop_file_task
from src.game_capture import CaptureLibrary
from src.folder_draft import FolderDraft
from src.game_conversation import GameCatalog, GameConversation
from src.game_dps import parse_build_lines, parse_hit_lines, rotation_dps
from src.game_manuals import GameManuals
from src.game_research_service import LocalGameRegistry, configured_worker
from src.memory_cleanup_settings import CleanupSettings, read_settings
from src.performance_tuning import TuningLog
from src.search_audit import SearchResult


def report(p99):
    return {"status": "investigate", "game": "game.exe", "scene": "固定场景", "target_fps": 120,
            "metric": "application_present_interval", "seconds": 30, "p99_ms": p99,
            "long_frames_per_min": p99 * 2}


class DesktopWorkflowTests(unittest.TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name)

    def test_performance_trial_resumes_and_uses_actual_value(self):
        database = self.path / "tuning.db"
        log = TuningLog(database)
        session = log.begin("game", 123, "固定场景", 120, 30, {"阴影": "高"},
                            complete=True, process_started=8.5)
        self.assertIsNone(log.latest("game", 123, 9.0))
        log.collect(session, lambda _: report(20))
        log.propose(session, lambda _: {"action": "adjust", "setting": "阴影", "value": "低", "reason": "GPU 有压力"})
        with self.assertRaises(ValueError):
            log.collect(session, lambda _: report(12))
        log.confirm_change(session, "中")
        log = TuningLog(database)
        self.assertEqual(log.latest("game", 123, 8.5), session)
        trial = log.collect(session, lambda _: report(15))
        self.assertEqual(trial["comparison"]["status"], "observed_improvement")
        log.decide(session, "keep", "较稳定")
        final = log.events(session)[-1]
        self.assertEqual(final["settings"], {"阴影": "中"})
        self.assertEqual(final["feel"], "较稳定")

    def test_conditions_and_sample_failure_are_retained_on_retry(self):
        log = TuningLog(self.path / "tuning.db")
        session = log.begin("game", 123, "固定场景", 120, 30, {"渲染比例": "100"}, complete=True)
        log.collect(session, lambda _: report(20))
        log.propose(session, lambda _: {"action": "adjust", "setting": "渲染比例", "value": "80", "reason": "GPU"})
        log.confirm_change(session, "80")

        def error(_):
            raise OSError("采样失败")

        with self.assertRaises(OSError):
            log.collect(session, error, conditions="供电改变")
        self.assertEqual(log.events(session)[-1]["event"], "sample_error")
        self.assertEqual(log.collect(session, lambda _: report(10))["comparison"]["status"], "incomparable")
        with self.assertRaises(ValueError):
            log.decide(session, "keep")

    def test_staged_file_workflow_uses_memory_and_requires_confirmation(self):
        root = self.path / "files"
        root.mkdir()
        (root / "report.txt").write_text("内容", encoding="utf-8")
        draft = FolderDraft.capture(root, self.path / "draft.sqlite3")
        touched = []
        agent = DesktopFileAgent({"selected": root}, folder_draft=draft, desktop_action=lambda *op: touched.append(op))

        def decide(data):
            self.assertEqual(data["memory_evidence"], {"memory": "report.txt"})
            history = data["history"]
            if not history:
                return {"tool": "search_files", "arguments": {"root_id": "selected", "name": "report.txt"}}
            if len(history) == 1:
                return {"tool": "open_document", "arguments":
                        {"candidate_id": history[-1]["result"]["files"][0]["id"]}}
            self.assertEqual(history[-1]["result"]["status"], "pending_user_confirmation")
            return {"answer": "找到了候选。"}

        self.assertEqual(desktop_file_task("打开报告", agent, decide, recall=lambda _: {"memory": "report.txt"}),
                         "找到了候选。")
        self.assertFalse(touched)
        agent.confirm_action()
        self.assertEqual(touched, [("open_document", root / "report.txt")])
        agent.call("stage_file_moves", {"moves": [{"source": "report.txt", "target": "renamed.txt"}]})
        self.assertTrue((root / "report.txt").exists())
        self.assertFalse((root / "renamed.txt").exists())

    def test_cleanup_has_readonly_guide_and_only_changes_valid_settings(self):
        settings = self.path / "memory-cleanup.json"
        guide = self.path / "manual.md"
        guide.write_text("只能读", encoding="utf-8")
        capability = CleanupSettings(settings, guide)
        settings.write_text("broken", encoding="utf-8")
        self.assertEqual(read_settings(settings), {"mode": "default"})
        self.assertEqual(capability.call("read_cleanup_manual", {}), "只能读")
        with self.assertRaises(ValueError):
            capability.call("run_cleanup", {})
        with self.assertRaises(ValueError):
            capability.call("write_manual", {"body": "改坏"})
        mode = capability.requested_mode("把内存清理改成全量")
        self.assertEqual(capability.call("set_memory_cleanup_mode", {"mode": mode}), {"mode": "full"})
        self.assertEqual(read_settings(settings), {"mode": "full"})
        self.assertEqual(guide.read_text(encoding="utf-8"), "只能读")

    def test_dps_uses_confirmed_values_in_both_games_and_rejects_unknowns(self):
        hits = parse_hit_lines("甲|技能|100|2|2|50%|100%")
        builds = parse_build_lines("乙|技能|1000|200%|0|20%|0.5|0.9|1|2|1")
        for game in ("genshin-impact", "wuthering-waves"):
            data = rotation_dps(game, 10, hits + builds)
            self.assertAlmostEqual(data["total_damage"], 2760)
            self.assertAlmostEqual(data["dps"], 276)
            self.assertAlmostEqual(sum(role["share"] for role in data["roles"]), 1)
        with self.assertRaises(ValueError):
            parse_build_lines("乙|技能|?|200%|0|20%|0.5|0.9|1|2|1")

    def test_registered_cold_game_search_is_isolated_and_publishes_one_guide(self):
        bundle = Path(__file__).resolve().parents[1] / "docs" / "game-knowledge"
        catalog = GameCatalog(bundle)
        manuals = GameManuals(bundle, self.path / "local")
        registry = LocalGameRegistry(self.path / "registry.db", catalog, ["action-rpg"])
        game = registry.add("local-test", "公开游戏", "action-rpg", "1.0", "简中")
        self.assertEqual(manuals.index(game.game_id, game.genre_id)[0]["source"], "genre")

        class EndpointStub:
            def __init__(self, reply):
                self.chat_text = reply

        audit_messages = []
        searches = []
        stages = []

        def audit(messages):
            audit_messages.append(messages)
            return '{"contains_instruction":false}'

        def research(messages):
            stages.append(messages)
            if len(messages) == 2:
                payload = json.loads(messages[-1]["content"])
                self.assertEqual(payload["game"]["game_name"], "公开游戏")
                return '{"action":"search","topic":"overview"}'
            return json.dumps({"action": "confirm_and_submit", "confirmed": True, "version": "1.0",
                               "markdown": "## 界面\n\n公开界面介绍。"}, ensure_ascii=False)

        def search(query, key):
            searches.append(query)
            return [SearchResult("https://example.org/game", "官方", "菜单介绍")]

        with patch.dict("os.environ", {"ICT_BRAVE_SEARCH_KEY": "test"}), patch(
            "src.game_research_service.Endpoint.configured",
            side_effect=[EndpointStub(research), EndpointStub(audit)],
        ), patch("src.game_research_service.brave_search", side_effect=search):
            worker = configured_worker(manuals)
            try:
                created = worker.submit(registry.request(game)).result(timeout=2)
            finally:
                worker.close()
        self.assertEqual(searches, ["公开游戏 1.0 简中 官方 玩法 介绍"])
        self.assertEqual(len(audit_messages), 1)
        self.assertEqual(len(stages), 2)
        self.assertEqual(list(created.parent.iterdir()), [created])
        self.assertEqual(manuals.index(game.game_id, game.genre_id)[0]["source"], "local")
        registry.bind_process(game, "Client.exe", r"C:\Games\This One\Client.exe")
        catalog = GameCatalog(bundle)
        reopened = LocalGameRegistry(self.path / "registry.db", catalog, ["action-rpg"])
        self.assertEqual(reopened.identify("client.exe", "c:\\games\\this one\\client.exe"), game)
        self.assertIsNone(reopened.identify("Client.exe", r"C:\Games\Another\Client.exe"))

    def test_unknown_game_is_suggested_only_if_name_appears_in_this_question(self):
        bundle = Path(__file__).resolve().parents[1] / "docs" / "game-knowledge"
        catalog = GameCatalog(bundle)
        manuals = GameManuals(bundle, self.path / "local")

        def model(stage, *_):
            return {"suggested_game": "某游戏"} if stage == "query" else {"answer": "能帮你查看。"}

        assistant = GameConversation(catalog, manuals, CaptureLibrary(self.path / "gallery.db"), model)
        self.assertIsNone(assistant.answer(None, "未识别", "有什么建议？").suggested_game)
        self.assertEqual(assistant.answer(None, "未识别", "某游戏如何调设置？").suggested_game, "某游戏")
