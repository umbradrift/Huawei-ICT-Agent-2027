from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import Mock,patch

from scripts.check_inference import check
from src.assistant.builtin import build
from src.assistant.panel import TaskCenter
from src.assistant.tasks import Journal,Session
from src.desk.flows import first_manuals,route


class Inference(TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.db = Journal(Path(folder.name)/"test.db")
        self.catalog = build()
        self.task = Session.create(self.db,self.catalog,"提取网页正文再生成校验清单")

    def test_replay(self):
        report = check()
        self.assertEqual([report[k]["requests"] for k in ("baseline","preload","local")],[9,6,0])
        self.assertLess(report["preload"]["prompt_state_bytes"],report["baseline"]["prompt_state_bytes"])

    def test_preference_and_explicit_routes(self):
        t = self.task
        with patch.dict("os.environ",ICT_PLANNER="direct"):
            self.assertEqual(route(t,prefer_local=True),"offline")
            self.assertEqual(route(t,team=True,prefer_local=True),"direct")
            t.change("context",hints=["local-only"])
            self.assertEqual(route(t,prefer_local=True),"direct")
            self.assertFalse(first_manuals(t))
            t.change("mode",hints=[],route="agentarts")
            self.assertEqual(route(t,prefer_local=True),"agentarts")
            t.note("不要联网")
            self.assertEqual(route(t),"offline")
        t = Session.create(self.db,self.catalog,"给实验报告转PDF并加水印")
        t.change("mode",route="direct")
        self.assertEqual(route(t,prefer_local=True),"direct")

    def test_no_preapproval_mutation(self):
        panel = Mock()
        panel.require.return_value = self.task
        panel.prefer_local.get.return_value = False
        with patch.dict("os.environ",ICT_PLANNER="direct"),patch("src.assistant.panel.chat_endpoint"),patch(
                "src.assistant.panel.linked",return_value=[]),patch("src.assistant.panel.confirm",return_value=False) as ask:
            TaskCenter.think(panel)
        self.assertIn("page_text",ask.call_args.args[-1])
        self.assertFalse(self.task.s["expanded"])
        panel.background.assert_not_called()

    def test_cycle(self):
        replies = [dict(action="search",query=q,group="",page=0) for q in ("甲","乙","甲")]
        ask = Mock(side_effect=replies)
        self.task.think(ask)
        self.assertEqual(ask.call_count,3)
        self.assertIn("重复检索",self.task.s["error"])
        self.assertEqual(self.task.s["state"],"paused")
        self.task.resume()
        self.task.think(lambda _:dict(action="ask",question="需要哪一份？"))
        self.assertEqual(self.task.s["state"],"ask")

    def test_local_review_first(self):
        panel = Mock()
        panel.require.return_value = self.task
        panel.prefer_local.get.return_value = True
        with patch("src.assistant.panel.chat_endpoint",side_effect=AssertionError):
            TaskCenter.think(panel)
        panel.local_plan.assert_called_once()
        panel.continuous.set.assert_called_once_with(False)
