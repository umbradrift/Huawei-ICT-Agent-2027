"""Smoke paths only. No registry, model, package server or installer required."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest

from src.action_review import Denial
from src.software_advisor import advise, software_request
from src.software_inventory import App, SoftwareLog, observations, attach_software
from src.software_packages import WinGet, NO_MATCH


class FakeRunner:
    current = None
    source = "https://cdn.winget.microsoft.com/cache"
    result = 0

    def __init__(self):
        self.calls = []

    def query(self, args):
        assert "--disable-interactivity" in args
        if args[0] == "source":
            return 0, json.dumps({"Name": "winget", "Arg": self.source,
                                  "Type": "Microsoft.PreIndexed.Package",
                                  "Identifier": "Microsoft.Winget.Source_8wekyb3d8bbwe"})
        assert "--source" in args
        if "--id" in args:
            assert args[args.index("--id") + 1] == "Example.Tool"
            assert "--exact" in args
        if args[0] == "show":
            if "--versions" in args:
                return 0, "2.0\n1.0"
            return 0, "已找到 示例 [Example.Tool]\n版本: " + args[args.index("--version") + 1]
        header = "名称   ID  版本 可用 源\n---------------------\n示例 Example.Tool "
        if args[0] == "search":
            return 0, header + "2.0"
        assert args[0] == "list"
        if self.current is None:
            return NO_MATCH, ""
        return 0, header + self.current + (" 2.0 winget\n1 upgrades available." if self.current == "1.0" else " winget")

    def change(self, args):
        self.calls.append(args)
        assert "--interactive" in args and "--exact" in args and "--source" in args
        if not self.result:
            self.current = None if args[0] == "uninstall" else args[args.index("--version") + 1]
        return self.result


class SoftwarePaths(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.log = SoftwareLog(self.root / "software.sqlite3")
        self.runner = FakeRunner()
        self.client = WinGet(self.log, self.runner)

    def test_local_change_and_disk_clue(self):
        first = App("one", "7-Zip", "1", location=str(self.root / "Apps"))
        self.log.record([first])
        apps = [first, App("two", "WinRAR"), App("three", "Example")]
        events = self.log.record(apps)
        self.assertIn("压缩工具", observations(apps, events))
        self.assertIn("同时新增", observations(apps, events))
        self.log.record([first], skipped=1)
        self.assertEqual(self.log.last()[1], apps)
        report = SimpleNamespace(root=self.root, clues=[("Apps/Data", 100, "请核对")], candidates=[])
        attach_software(report, self.log)
        self.assertIn("7-Zip", report.clues[0][2])
        self.assertFalse(report.candidates)

    def test_install_update_remove(self):
        client = self.client
        pkg = client.search("example")[0].id
        self.assertIn("1.0", client.versions(pkg))
        plan = client.preview("install", pkg, "1.0")
        with self.assertRaises(ValueError):
            client.apply(plan)
        self.assertFalse(self.runner.calls)
        self.assertIn("已确认版本 1.0", client.apply(plan, confirmed=True))
        with self.assertRaises(ValueError):
            client.apply(plan, confirmed=True)
        self.assertEqual(client.upgrades()[0].available, "2.0")
        self.assertIn("已确认版本 2.0", client.apply(client.preview("upgrade", pkg), confirmed=True))
        self.assertIn("不再列出", client.apply(client.preview("uninstall", pkg), confirmed=True))
        self.assertEqual(len(self.runner.calls), 3)
        self.assertEqual(self.log.history()[0][1], "卸载")

    def test_changed_state_source_and_cancel(self):
        client = self.client
        self.runner.current = "1.0"
        plan = client.preview("uninstall", "Example.Tool")
        self.runner.current = "2.0"
        with self.assertRaises(ValueError):
            client.apply(plan, confirmed=True)
        plan = client.preview("uninstall", "Example.Tool")
        self.runner.source = "https://invalid.example"
        with self.assertRaises(ValueError):
            client.apply(plan, confirmed=True)
        self.assertFalse(self.runner.calls)
        self.runner.source = FakeRunner.source
        self.runner.result = 1
        result = client.apply(client.preview("uninstall", "Example.Tool"), confirmed=True)
        self.assertIn("取消或失败", result)
        self.assertEqual(self.runner.current, "2.0")

    def test_agent_search_and_decline(self):
        self.assertTrue(software_request("帮我安装 7-Zip"))
        calls = []
        replies = iter([dict(answer="查找", action="search", query="example"),
                        dict(answer="建议预览", action="install", index=0),
                        dict(answer="保留现状", action="answer")])

        def ask(data):
            calls.append(data)
            return next(replies)

        answer, _, choice = advise("安装示例", [App("x", "示例", location="private-path")], [],
                                   ask, self.client.search, lambda _: Denial("再等等"))
        self.assertIn("再等等", calls[-1]["denial"]["message"])
        self.assertNotIn("private-path", repr(calls))
        self.assertEqual(answer, "保留现状")
        self.assertIsNone(choice)
        self.assertFalse(self.runner.calls)
