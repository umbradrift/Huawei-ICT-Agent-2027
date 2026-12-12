"""Targeted paths for workflows 01 to 10, without changing a real Windows host."""

import json
import sys
import unittest
from contextlib import contextmanager, nullcontext
from hashlib import sha256
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import Mock, patch
from uuid import uuid4

from src.assistant.builtin import build
from src.assistant.catalog import Context
from src.assistant.outputs import verified_files
from src.assistant.transfer import snapshot
from src.diagnostics import Scope, collect
from src.everyday import devices
from src.everyday.checkup import checkup
from src.everyday.downloads import Downloads
from src.everyday.recovery import Shelter, find_missing, leftovers, recover
from src.everyday.software import guide, prerequisites, repair_plan, tutorial
from src.game_capture_app import CaptureApp
from src.search_audit import SearchAuditRejected, SearchResult
from src.software_inventory import App, SoftwareLog
from src.software_packages import WinGet
from tests.test_software import FakeRunner


class LocalCase(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.ctx = Context(self.root, destination=self.root, token=uuid4().hex)


class Apps(LocalCase):
    def test_dispatch(self):
        catalog = build()
        for query, key in [
            ("软件使用助手", "operate"),
            ("故障修复", "repair"),
            ("安装软件", "install"),
            ("卸载残留", "residue"),
            ("文件找回", "recover"),
            ("下载管理", "queue"),
            ("外设管理", "peripherals"),
            ("多显示器", "screens"),
            ("音频管理", "audio"),
            ("电脑体检", "checkup"),
        ]:
            self.assertEqual(catalog.search(query)["cards"][0]["id"], key)
        host = Mock()
        for key, panel in [
            ("repair", "Maintenance"),
            ("recover", "Finder"),
            ("residue", "Maintenance"),
            ("queue", "QueuePanel"),
            ("peripherals", "DevicePanel"),
            ("audio", "DevicePanel"),
            ("screens", "DevicePanel"),
            ("checkup", "CheckupPanel"),
        ]:
            with patch("src.game_capture_app." + panel, autospec=True) as opened:
                CaptureApp.open_task_panel(host, "owner", key, "goal")
                opened.assert_called_once()

    def test_natural_language_shortcuts(self):
        from src.everyday.panels import requested

        for message, key in [
            ("给电脑做个体检", "checkup"),
            ("找回误删的文件", "recover"),
            ("测试麦克风", "audio"),
            ("查看下载队列", "queue"),
            ("/pc 电脑体检", None),
            ("游戏里的应用音量", None),
        ]:
            self.assertEqual(requested(message), key)
        host = Mock()
        CaptureApp.local_request(host, "测试麦克风")
        host.open_task_panel.assert_called_once_with(host.chat.window, "audio", "测试麦克风")

    def test_guidance(self):
        text, query = guide(
            "EXCEL.EXE",
            "我要筛选表格",
            [
                {"name": "筛选", "role": "Button", "actions": ["invoke"]},
                {"name": "筛选私人", "role": "Edit", "actions": ["type"]},
            ],
        )
        self.assertIn("控件  筛选", text)
        self.assertNotIn("私人", text)
        self.assertIn("site:support.microsoft.com", query)
        search = lambda q: [SearchResult("https://example.org", "说明", "示例")]
        self.assertIn("说明", tutorial(query, search, lambda _: '{"contains_instruction":false}'))
        with self.assertRaises(SearchAuditRejected):
            tutorial(query, search, lambda _: '{"contains_instruction":true}')

    def test_install_location(self):
        runner = FakeRunner()
        client = WinGet(SoftwareLog(self.root / "apps.db"), runner)
        plan = client.preview("install", "Example.Tool", parent=self.root)
        self.assertEqual(plan.location, str(self.root / "Example.Tool"))
        client.apply(plan, confirmed=True)
        self.assertEqual(runner.calls[-1][-2:], ["--location", plan.location])
        result = prerequisites("VCRedist", [App("id", "VCredist x64", "14.0")])
        self.assertIn("14.0", result)
        self.assertIn("包详情中有相关字样", result)

    def test_stop_on_occupied_target(self):
        runner = FakeRunner()
        client = WinGet(SoftwareLog(self.root / "apps.db"), runner)
        plan = client.preview("install", "Example.Tool", parent=self.root)
        Path(plan.location).mkdir()
        with self.assertRaises(ValueError):
            client.apply(plan, confirmed=True)
        self.assertEqual(runner.calls, [])

    def test_guided_repair(self):
        report = collect(Scope("app"), {"disk": {"free": 1, "percent": 1}}.__getitem__)
        self.assertIn("磁盘助手", repair_plan(report))


class Recovery(LocalCase):
    def setUp(self):
        super().setUp()
        self.app = self.root / "Example"
        self.cache = self.app / "Cache"
        self.cache.mkdir(parents=True)
        self.config = self.app / "app.ini"
        self.config.write_text("version=1")
        self.store = Shelter(self.root / "held.db", [self.root])

    def test_reversible_config(self):
        plan = self.store.preview(self.config, "试重置软件配置")
        with self.assertRaises(ValueError):
            self.store.apply(plan)
        key = self.store.apply(plan, confirmed=True)
        self.assertFalse(self.config.exists())
        self.config.write_text("new")
        with self.assertRaises(ValueError):
            self.store.restore(key, confirmed=True)
        self.assertEqual(self.config.read_text(), "new")
        self.config.unlink()
        self.store.restore(key, confirmed=True)
        self.assertEqual(self.config.read_text(), "version=1")
        self.assertEqual(self.store.get(key)[1], "restored")

    def test_crash_after_move(self):
        plan = self.store.preview(self.config, "试重置软件配置")
        with patch.object(self.store, "_change", side_effect=RuntimeError()), self.assertRaises(RuntimeError):
            self.store.apply(plan, confirmed=True)
        key = self.store.history()[0][0]
        store = Shelter(self.root / "held.db", [self.root])
        self.assertEqual(store.reconcile(key)[1], "held")
        store.restore(key, confirmed=True)
        self.assertTrue(self.config.exists())

    def test_only_recycle_unchanged_cache(self):
        (self.cache / "item").write_bytes(b"cache")
        (self.app / "other.exe").touch()
        self.assertEqual(set(leftovers("Example", [self.root])), {self.config, self.cache})
        plan = self.store.preview(self.cache, "暂存卸载残留")
        key = self.store.apply(plan, confirmed=True)
        send = Mock(side_effect=lambda p: Path(p).rename(self.root / "trash"))
        with patch.dict(sys.modules, {"send2trash": SimpleNamespace(send2trash=send)}):
            (plan.saved / "changed").touch()
            with self.assertRaises(ValueError):
                self.store.recycle_cache(key, confirmed=True)
            send.assert_not_called()
            (plan.saved / "changed").unlink()
            self.store.recycle_cache(key, confirmed=True)
            self.assertEqual(self.store.get(key)[1], "recycled")
            self.assertTrue((self.root / "trash" / "item").exists())
            key = self.store.apply(self.store.preview(self.config, "暂存卸载残留"), confirmed=True)
            with self.assertRaises(ValueError):
                self.store.recycle_cache(key, confirmed=True)
            send.assert_called_once()

    def test_reject_modified_or_out_of_scope(self):
        plan = self.store.preview(self.config, "试重置软件配置")
        self.config.write_text("new")
        with self.assertRaises(ValueError):
            self.store.apply(plan, confirmed=True)
        other = self.root / "Microsoft"
        other.mkdir()
        (other / "preferences.ini").touch()
        for path in [other / "preferences.ini", self.app, self.root]:
            with self.assertRaises(ValueError):
                self.store.preview(path, "trial")

    def test_recover_sources_and_avoid_overwrite(self):
        recycle = self.root / "$Recycle.Bin" / "account"
        recycle.mkdir(parents=True)
        old = recycle / "$R000.txt"
        old.write_bytes(b"old")
        new = self.root / "report.txt"
        new.write_bytes(b"now")
        (self.app / "report.asd").touch()
        items, _ = find_missing(
            "report", [self.app], [{"path": str(old), "name": "report"}], [{"path": str(new)}]
        )
        self.assertEqual({r.origin for r in items}, {"自动保存或备份", "回收站", "近期文件"})
        item = next(r for r in items if r.origin == "回收站")
        result = recover(self.ctx, item)
        (copy,) = verified_files(result.receipt)
        self.assertEqual(copy.name, "report.txt")
        self.assertEqual(copy.read_bytes(), b"old")
        self.assertEqual(new.read_bytes(), b"now")
        old.write_bytes(b"other")
        with self.assertRaises(ValueError):
            recover(self.ctx, item)

    def test_restore_manifest(self):
        self.ctx.inputs = [self.config]
        result = snapshot(self.ctx, "backup")
        files, _ = find_missing("backup.zip", [result.receipt["root"]])
        self.ctx.token = uuid4().hex
        result = recover(self.ctx, files[0], archive=True)
        (path,) = verified_files(result.receipt)
        self.assertEqual(path.read_bytes(), self.config.read_bytes())


class Queue(LocalCase):
    def setUp(self):
        super().setUp()
        self.db = Downloads(self.root / "queue.db")
        self.url = "https://example.invalid/report.pdf"
        self.key = self.db.add(self.url, self.root, sha256(b"abcdef").hexdigest())

    @staticmethod
    def serve(status=200, data=b"abcdef", tag='"one"', content_range="bytes 3-5/6", requests=None):
        @contextmanager
        def fake(url, headers):
            if requests is not None:
                requests.append(headers)
            info = {"Content-Length": str(len(data)), "ETag": tag, "Content-Range": content_range}
            stream = BytesIO(data)
            yield SimpleNamespace(status=status, getheader=info.get, read=lambda n: stream.read(min(n, 3)))

        return fake

    def pause(self):
        self.db.run(self.key, lambda: self.db.rows()[0]["received"] == 3, self.serve())
        self.assertEqual(self.db.rows()[0]["status"], "paused")

    def test_persisted_range_and_dedup(self):
        self.pause()
        store = Downloads(self.db.path)
        calls = []
        store.run(self.key, lambda: False, self.serve(206, b"def", requests=calls))
        self.assertEqual(calls[0]["Range"], "bytes=3-")
        self.assertEqual(calls[0]["If-Range"], '"one"')
        result = store.rows()[0]
        self.assertEqual(result["status"], "done")
        (path,) = verified_files(json.loads(result["receipt"]))
        self.assertEqual(path.parent.name, "文档")
        self.assertEqual(path.read_bytes(), b"abcdef")
        second = store.add("https://example.invalid/again.pdf", self.root)
        store.run(second, lambda: False, self.serve())
        self.assertEqual(store.rows()[1]["status"], "duplicate")
        self.assertEqual(len(list(self.root.glob("ICT-*"))), 1)
        store.remove(self.key)
        self.assertTrue(path.exists())

    def test_reject_wrong_version_range_digest_and_https(self):
        self.pause()
        for source in [
            self.serve(206, b"def", tag='"other"'),
            self.serve(206, b"def", content_range="bytes 2-4/6"),
            self.serve(302),
            self.serve(data=b"wrong"),
        ]:
            with self.assertRaises(ValueError):
                self.db.run(self.key, lambda: False, source)
        self.assertFalse(list(self.root.glob("ICT-*")))
        for url in [self.url, "http://example.invalid", "https://example.invalid/?token=x"]:
            with self.assertRaises(ValueError):
                self.db.add(url, self.root)

    def test_safe_restart_when_range_ignored(self):
        self.pause()
        self.db.run(self.key, lambda: False, self.serve())
        self.assertEqual(self.db.rows()[0]["status"], "done")

    def test_interrupted_lease(self):
        with self.db.db() as db:
            db.execute("UPDATE jobs SET token=?,status='running'", (uuid4().hex,))
        with self.assertRaises(ValueError):
            self.db.remove(self.key)
        self.db.recover(self.key)
        self.assertEqual(self.db.rows()[0]["status"], "paused")


class Equipment(LocalCase):
    def test_peripheral_clues(self):
        records = {
            "peripherals": [{"kind": "AudioEndpoint", "code": 28, "name": "mic"}],
            "printers": [{"name": "Device", "offline": True, "default": True}],
        }
        lines = devices.peripheral_report(records.__getitem__)
        self.assertIn("驱动未安装", lines[0])
        self.assertIn("脱机", lines[1])
        self.assertIn("未取得", devices.peripheral_report(Mock(side_effect=OSError()))[0])

    def test_display_with_negative_coordinates(self):
        screen = devices.Screen(
            "screen", (-1920, 0, 0, 1080), (-1920, 0, 0, 1040), False, (1920, 1080), 144, 125
        )
        self.assertEqual(devices.placement(screen, "左半屏"), (-1920, 0, -960, 1040))
        self.assertEqual(devices.placement(screen, "右半屏"), (-960, 0, 0, 1040))
        self.assertIn("144 Hz", screen.describe())
        win = SimpleNamespace(hwnd=200)
        target = (win, "title")

        def rect(hwnd, ptr):
            ptr._obj.right, ptr._obj.bottom = 800, 600
            return True

        with patch.object(devices, "windows", return_value=[target]), patch.object(devices, "Windows") as cls:
            api = cls.return_value
            api.bind.return_value = win
            api.user.IsZoomed.return_value = False
            api.user.GetWindowRect.side_effect = rect
            with self.assertRaises(ValueError):
                devices.place(target, screen.work, (0, 0, 100, 100))
            api.user.MoveWindow.assert_not_called()
            self.assertEqual(devices.place(target, screen.work)[0], (0, 0, 800, 600))
            api.user.MoveWindow.assert_called_once_with(200, -1920, 0, 1920, 1040, True)

    def test_volume_guard_and_restore(self):
        key = ("unique", 99)
        gain = Mock()
        before = ("sound", 40, False)
        after = ("sound", 20, False)
        old = {key: (*before, gain)}
        new = {key: (*after, gain)}
        with patch.object(devices, "sessions", side_effect=[old, new, new, old, {}]):
            self.assertEqual(devices.adjust(key, before, 20), after)
            self.assertEqual(devices.adjust(key, after, 40), before)
            with self.assertRaises(ValueError):
                devices.adjust(key, before, 30)
        self.assertEqual(gain.SetMasterVolume.call_count, 2)

    def test_level_only(self):
        sd = Mock()
        sd.query_devices.return_value = {"name": "demo", "default_samplerate": 8000}
        stream = Mock()
        stream.read.return_value = (memoryview(b"\0\x40" * 800), False)
        sd.RawInputStream.return_value = nullcontext(stream)
        with patch.dict(sys.modules, {"sounddevice": sd}):
            self.assertIn("-6.0 dBFS", devices.microphone())
            self.assertEqual(stream.read.call_count, 20)

    def test_compare_local_checkups_and_partial_probes(self):
        data = {
            "resource": {"cpu": 7, "memory": 95, "available": 1},
            "disk": {"free": 25, "percent": 12},
            "network": [{"v4": "Internet", "v6": "no"}],
            "temperature": None,
            "hardware": [{"cpu": "private CPU", "gpu": ["secret GPU"], "ram": 8 * 2**30}],
            "crash": [],
            "device": [],
        }
        self.ctx.reader = data.__getitem__
        with (
            patch(
                "src.everyday.checkup.windows_settings.startup", return_value=([("private-app", "user")], [])
            ),
            patch("src.everyday.checkup.inventory", return_value=([1], 0)),
        ):
            result = checkup(self.ctx)
            self.assertEqual(result.status, "ok")
            self.assertTrue(result.metrics["partial"])
            self.assertEqual(result.metrics["crashes"], 0)
            self.assertNotIn("events", json.dumps(result.metrics))
            self.assertIn("private-app", result.local)
            self.assertNotIn("private", result.fact + str(result.metrics))
            data["resource"]["memory"] = 80
            self.assertIn("95 → 80", checkup(self.ctx).local)
        self.ctx.reader = Mock(side_effect=OSError())
        with (
            patch("src.everyday.checkup.windows_settings.startup", side_effect=OSError()),
            patch("src.everyday.checkup.inventory", side_effect=OSError()),
        ):
            self.assertEqual(checkup(self.ctx).status, "missing")
