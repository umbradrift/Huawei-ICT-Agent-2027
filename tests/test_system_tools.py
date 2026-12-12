"""Windows adapters are stubbed. Use real files, PATH ordering and persistent SQLite state."""
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import Mock, patch

from src.assistant.builtin import build
from src.game_capture_app import CaptureApp
from src.software_inventory import App
from src.system_tools import TOOLS, requested, diagnose, locks, thermal, snapshot
from src.system_tools.environment import PathSession, compact, inspect_environment
from src.system_tools.panel import SystemPanel
from src.system_tools.report import Entry, Report, changes
from tests.test_settings import FakePower as BasePower


class FakePower(BasePower):
    def __init__(self):
        super().__init__()
        self.values["dc", "lid"] = 1


class Case(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.db = self.root/"system.db"


class Dispatch(Case):
    def test_catalog_and_chat(self):
        catalog = build()
        host = Mock()
        for key, (title, _) in TOOLS.items():
            with self.subTest(key=key):
                self.assertEqual(catalog.search(title)["cards"][0]["id"], key)
                self.assertEqual(catalog.tools[key].mode, "panel")
                self.assertTrue(CaptureApp.local_request(host, title))
                host.open_task_panel.assert_called_with(host.chat.window, key, title)
                with patch("src.system_tools.panel.SystemPanel") as target:
                    CaptureApp.open_task_panel(host, "owner", key, title)
                    target.assert_called_once_with("owner", host.screenshot_panel, key)

    def test_shortcuts(self):
        for prompt, key in [
            ("为什么开机这么慢", "boot"), ("检查一下电池健康", "battery"),
            ("查看GPU温度", "thermal"), ("如何回退显卡驱动", "drivers"),
            ("Windows 更新失败怎么办", "updates"), ("默认播放器", "associations"),
            ("文件正在使用", "locks"), ("硬盘温度", "storage"),
            ("检查PATH", "runtimes"), ("对比系统快照", "snapshot"),
            ("/settings 开机启动", None), ("游戏过热", None), ("电脑体检", None),
        ]:
            self.assertEqual(requested(prompt), key, prompt)

    def test_no_sampling_on_launch(self):
        service = Mock()
        service.library.path = self.root/"app.db"
        with patch("src.everyday.panels.tk"), patch("src.everyday.panels.ttk"), \
                patch("src.everyday.panels.ScrolledText"), patch("src.system_tools.panel.ttk"), \
                patch.object(SystemPanel, "run") as worker, patch("src.system_tools.panel.open_page") as page:
            for key in TOOLS:
                panel = SystemPanel(Mock(), service, key)
                self.assertFalse(panel.busy)
                self.assertIsNone(panel.report)
            worker.assert_not_called()
            page.assert_not_called()

    def test_handoff_denial(self):
        panel = Mock()
        panel.list.curselection.return_value = ()
        with patch("src.system_tools.panel.confirm", return_value=False), \
                patch("src.system_tools.panel.open_page") as page:
            SystemPanel.handoff(panel, "更新历史", "history")
            page.assert_not_called()

    def test_power_confirmation_and_recheck(self):
        panel = Mock()
        panel.data = self.root
        panel.report = Report([Entry("供电", "current", "电池", "50%")], complete={"供电"})
        panel.require.return_value = panel.report
        api = FakePower()
        with patch("src.system_tools.panel.simpledialog.askinteger", return_value=4), \
                patch("src.windows_settings.NativePower", return_value=api), \
                patch("src.system_tools.panel.confirm", side_effect=[False, True]):
            SystemPanel.power(panel)
            self.assertEqual(api.writes, [])
            SystemPanel.power(panel)
            self.assertEqual(api.values["dc", "screen"], 240)
            self.assertEqual(api.values["ac", "screen"], 180)
            panel.refresh.assert_called_once()


class Reading(Case):
    def test_boot_baseline_and_purpose(self):
        items = [dict(event=100, stamp=str(i), ms=n, main=12000, post=1000)
                 for i, n in enumerate([20000, 14000, 16000])]
        items.append(dict(event=101, stamp="time", app="steam.exe", ms=3000))
        with patch.object(diagnose.native, "startup", return_value=([("Steam", "当前用户"),
                    ("Windows Defender", "全机")], [])):
            result = diagnose.boot_report(lambda _: items)
        self.assertIn("+5.0 秒", result.summary())
        self.assertIn("游戏启动器", result.rows[0].value)
        self.assertIn("先保留", result.rows[1].guidance)
        self.assertIn("3.0 秒", result.rows[-1].value)

    def test_events_unavailable(self):
        with patch.object(diagnose.native, "startup", return_value=([("Steam", "个人")], [])):
            result = diagnose.boot_report(Mock(side_effect=PermissionError))
        self.assertNotIn("启动事件", result.state())
        self.assertIn("启动登记", result.state())
        self.assertIn("未完整", result.summary())

    def test_battery_rate_and_unknown_capacity(self):
        cells = [dict(design=60000, full=48000, remaining=20000, rate=10000, relative=False, draining=True),
                 dict(design=0, full=123, rate=0xffffffff, draining=True),
                 dict(design=100, full=99, rate=40, relative=True, draining=True)]
        with patch.object(diagnose.native, "NativePower", FakePower), \
                patch("psutil.sensors_battery", return_value=Mock(percent=42, power_plugged=False, secsleft=960)):
            result = diagnose.battery_report(lambda _: cells)
        rows = result.state()["电池容量"]
        self.assertIn("80.0%", rows["1"][1])
        self.assertIn("120 分钟", rows["1"][1])
        self.assertIn("10.0 W", rows["1"][1])
        self.assertIn("信息不足", rows["2"][1])
        self.assertNotIn(" W", rows["3"][1])
        self.assertIn("电源方案", result.state())

    def test_partial_power_does_not_hide_other_settings(self):
        with patch.object(diagnose.native, "NativePower", BasePower), patch("psutil.sensors_battery", return_value=None):
            report = diagnose.battery_report(lambda _: [])
        self.assertNotIn("电源方案", report.state())
        self.assertTrue(any(r.value == "未能读取" for r in report.rows))
        self.assertTrue(any(r.key == "screendc" for r in report.rows))

    def test_no_battery(self):
        with patch.object(diagnose.native, "NativePower", FakePower), \
                patch("psutil.sensors_battery", return_value=None):
            result = diagnose.battery_report(Mock(side_effect=OSError))
        self.assertIn("没有报告电池", result.summary())
        self.assertIn("电源方案", result.state())

    @staticmethod
    def sensors(temp, clock, load, device="gpu-nvidia", sensor="0"):
        return [dict(Identifier=f"/{device}/0/{kind}/{sensor}", SensorType=kind, Name=name, Value=value)
                for kind, name, value in [("Temperature", "GPU Core", temp), ("Clock", "GPU Core", clock),
                                          ("Load", "GPU Core", load), ("Power", "GPU Board", 138)]]

    def test_sensor_clue_and_load_guard(self):
        before = thermal.frame(self.sensors(78, 2000, 92))
        after = thermal.frame(self.sensors(86, 1500, 95))
        self.assertIn("发现高负载", thermal.analyze([before, after]).summary())
        for rows in [self.sensors(86, 1500, 22), self.sensors(86, 1500, 92, sensor="1"),
                     self.sensors(86, 1500, 92, "amdcpu")]:
            self.assertNotIn("发现高负载", thermal.analyze([before, thermal.frame(rows)]).summary())

    def test_missing_and_cancelled_sensors(self):
        with patch.object(thermal, "fallback", return_value={}):
            self.assertFalse(thermal.sample(Mock(), lambda: []).rows)
        self.assertFalse(thermal.frame([dict(Identifier="/cpu/0/t/0", SensorType="Temperature", Value=float("nan"))]))
        with self.assertRaises(InterruptedError):
            thermal.sample(Mock(side_effect=InterruptedError))
        read = Mock(return_value=self.sensors(60, 1400, 50))
        result = thermal.sample(Mock(), read, Mock())
        self.assertEqual(read.call_count, 5)
        self.assertIn("5 轮", result.summary())

    def test_no_sensor_cpu_fallback(self):
        with patch("psutil.cpu_percent", return_value=25), patch("psutil.cpu_freq", return_value=None):
            result = thermal.sample(Mock(), lambda: [], Mock())
        self.assertIn("系统 CPU", result.summary())
        self.assertEqual(len(result.rows), 1)
        self.assertNotIn("发现高负载", result.summary())

    def test_fixed_driver_source_and_denial(self):
        self.assertIn("www.nvidia.com", diagnose.driver_source("NVIDIA"))
        self.assertIn("support.microsoft.com", diagnose.driver_source("https://other.invalid"))
        panel = Mock()
        panel.selected.return_value = Entry("驱动", "1", "Example", "Intel · v1")
        with patch("src.system_tools.panel.confirm", return_value=False), patch("webbrowser.open") as browse:
            SystemPanel.driver_link(panel)
            browse.assert_not_called()

    def test_update_hresult(self):
        entry = dict(id="a", stamp="2026", action=1, status=4, title="KB1000", code=0xC1900101-2**32)
        source = {"update_history": [entry], "os_build": [dict(name="Windows", version="10", revision=1, arch="64")]}
        result = diagnose.update_report(source.__getitem__)
        self.assertIn("0xC1900101", result.rows[-1].value)
        self.assertIn("驱动兼容", result.rows[-1].guidance)
        self.assertIn("1 次", result.summary())
        entry.update(status=2, code=0)
        self.assertIn("安装成功", diagnose.update_report(source.__getitem__).rows[-1].name)

    def test_association_validation(self):
        with patch.object(diagnose.native, "associations", side_effect=lambda keys: dict.fromkeys(keys, "Player")) as f:
            report = diagnose.defaults_report("FLAC")
            self.assertIn(".flac", report.state()["默认应用"])
            self.assertIn("https", report.state()["默认应用"])
            for ext in ("https://site", "../png", "txt;foo"):
                with self.assertRaises(ValueError):
                    diagnose.defaults_report(ext)
            f.assert_called_once()

    def test_storage_partial_and_errors(self):
        rows = dict(volumes=[dict(drive="E:", removable=True, system="exFAT", size=100, free=5)],
                    physical=[dict(number="1", name="SSD", kind="SSD", status="Warning", operational="OK",
                                   size=10**12, bus="USB", temperature=None, readErrors=4)])
        result = diagnose.storage_report(rows.__getitem__)
        self.assertIn("不足", result.rows[0].guidance)
        self.assertIn("不可纠正", result.summary())
        self.assertNotIn("None", result.rows[1].value)
        del rows["physical"]
        self.assertEqual(set(diagnose.storage_report(rows.__getitem__).state()), {"卷"})

    def test_file_lock_recheck(self):
        path = self.root/"lock.txt"
        path.write_text("source")
        result = locks.inspect_file(path, lambda _: [(42, "Editor", 1), (12, "Service", 3)])
        self.assertIn("Editor", result.rows[1].line())
        self.assertIn("关键", result.rows[2].guidance)
        self.assertEqual(path.read_text(), "source")
        empty = locks.inspect_file(path, lambda _: [])
        self.assertIn("未发现", empty.summary())
        self.assertIn("不再列出", changes(result.state(), empty.state())[0])

    def test_replaced_file(self):
        path = self.root/"file"
        path.write_text("old")
        with self.assertRaises(ValueError):
            locks.inspect_file(path, lambda p: p.write_text("different") or [])
        with self.assertRaises(ValueError):
            locks.inspect_file(self.root, Mock())

    def test_restart_manager_retries_and_closes(self):
        api = Mock()
        api.RmStartSession.return_value = api.RmRegisterResources.return_value = 0
        def get_list(handle, needed, count, buf, why):
            if buf is None:
                needed._obj.value = 1
                return 234
            buf[0].process.pid, buf[0].name, buf[0].kind = 77, "Editor", 1
            return 0
        api.RmGetList.side_effect = get_list
        with patch.object(locks, "require_windows"), patch.object(locks.ct, "WinDLL", create=True, return_value=api):
            self.assertEqual(locks.restart_manager(self.root/"demo"), [(77, "Editor", 1)])
            api.RmEndSession.assert_called_once()
            api.RmGetList.side_effect = OSError
            with self.assertRaises(OSError):
                locks.restart_manager(self.root/"demo")
            self.assertEqual(api.RmEndSession.call_count, 2)


class FakePath:
    def __init__(self):
        self.value = r"C:\private\bin;;D:\apps;C:\private\bin;E:\java;E:\java;D:\apps;"
        self.kind = 2
        self.writes = []

    def read(self):
        return self.value, self.kind

    def write(self, value, kind):
        self.writes.append((value, kind))
        self.value, self.kind = value, kind

    def notify(self):
        return True


class Environment(Case):
    def setUp(self):
        super().setUp()
        self.api = FakePath()
        self.session = PathSession(self.db, self.api)

    def test_duplicate_roundtrip_no_raw_values(self):
        original = self.api.value
        plan = self.session.preview()
        self.assertEqual(plan.new, r"C:\private\bin;;D:\apps;E:\java;")
        self.assertTrue(self.session.apply(plan, confirmed=True))
        self.assertNotIn(b"private", self.db.read_bytes())
        reopened = PathSession(self.db, self.api)
        key, _, status = reopened.history()[0]
        self.assertEqual(status, "已复核")
        reopened.apply(reopened.restore(key), confirmed=True)
        self.assertEqual(self.api.value, original)
        self.assertEqual(reopened.history()[0][-1], "已恢复")
        self.assertEqual(self.api.kind, 2)

    def test_stale_and_unapproved(self):
        plan = self.session.preview()
        with self.assertRaises(ValueError):
            self.session.apply(plan)
        self.api.kind = 1
        with self.assertRaises(ValueError):
            self.session.apply(plan, confirmed=True)
        self.assertFalse(self.api.writes)
        with self.assertRaises(ValueError):
            compact('"A;B";C')
        self.assertEqual(compact("A;a; A;;")[1], ())

    def test_recovery_after_interrupt(self):
        plan = self.session.preview()
        original_write = self.api.write
        def interrupt(value, kind):
            original_write(value, kind)
            raise OSError()
        with patch.object(self.api, "write", interrupt), self.assertRaises(OSError):
            self.session.apply(plan, confirmed=True)
        self.assertEqual(self.session.history()[0][-1], "待复核")
        restored = self.session.restore(1)
        self.assertEqual(restored.new, plan.old)
        self.api.value += ";changed"
        with self.assertRaises(ValueError):
            self.session.apply(restored, confirmed=True)
        with self.assertRaises(ValueError):
            self.session.restore(1)

    def test_reject_edited_history(self):
        self.session.apply(self.session.preview(), confirmed=True)
        with sqlite3.connect(self.db) as db:
            db.execute("UPDATE path_changes SET pairs='[[2,1]]'")
        db.close()
        with self.assertRaises(ValueError):
            self.session.restore(1)
        self.assertEqual(len(self.api.writes), 1)

    def test_multiple_installations_and_no_execution(self):
        for name in ("one", "two"):
            folder = self.root/name
            folder.mkdir()
            (folder/"python.exe").write_bytes(b"not executable")
        env = {"PATH": ";".join(str(self.root/x) for x in ("one", "two", "one")),
               "SECRET": "private", "JAVA_HOME": "sensitive"}
        with patch("subprocess.Popen") as launch:
            report = inspect_environment(env, separator=";", read_version=lambda p: p.parent.name)
        self.assertEqual(len(report.state()["工具候选"]), 2)
        self.assertIn("重复", report.state()["搜索路径"]["3"][1])
        self.assertNotIn("private", str(report))
        self.assertNotIn("sensitive", str(report))
        launch.assert_not_called()


class Snapshot(Case):
    def setUp(self):
        super().setUp()
        self.store = snapshot.Snapshots(self.db)
        self.driver = dict(id="device-private-id", name="Demo Device", vendor="Demo", kind="Audio",
                           date="2026-12", signed=True, version="1.0", inf="oem1.inf")

    def test_change_and_history(self):
        before = diagnose.driver_report(lambda _: [self.driver])
        first = self.store.save("升级前", before)
        after = diagnose.driver_report(lambda _: [dict(self.driver, version="2.0")])
        second = self.store.save("升级后", after)
        db = snapshot.Snapshots(self.db)
        self.assertEqual(len(db.history()), 2)
        self.assertNotIn("device-private-id", str(db.read(first)))
        line, = db.compare(first, second)
        self.assertIn("变化", line)
        self.assertIn("1.0", line)
        self.assertIn("2.0", line)
        db.remove(first)
        with self.assertRaises(ValueError):
            db.read(first)

    def test_full_then_incomplete(self):
        read = {"os_build": [dict(name="Windows", version="10", revision=1, arch="64")],
                "driver_list": [self.driver]}.__getitem__
        api = FakePower()
        with patch.object(diagnose.native, "NativePower", return_value=api), \
                patch.object(diagnose.native, "startup", return_value=([("Steam", "Run")], [])), \
                patch.object(diagnose.native, "associations", return_value={".txt": "Editor"}), \
                patch.object(snapshot, "inventory") as inventory:
            inventory.return_value = [App("demo", "Demo", "1", location="private-folder")], 0
            before = snapshot.capture(Mock(), read)
            self.assertEqual(before.complete, set(snapshot.SCOPES))
            self.assertNotIn("private-folder", str(before.state()))
            inventory.return_value = [], 1
            api.values["dc", "screen"] = 180
            after = snapshot.capture(Mock(), read)
        result = "\n".join(changes(before.state(), after.state()))
        self.assertIn("跳过对比", result)
        self.assertIn("电源方案", result)
        self.assertNotIn("不再列出", result)

    def test_partial_or_ambiguous_drivers(self):
        for data in ([], [self.driver, self.driver], [dict(self.driver, id=""), self.driver]):
            report = diagnose.driver_report(lambda _: data)
            self.assertNotIn("驱动", report.state())
            self.assertIn("未完整", report.summary())

    def test_snapshot_rejects_unrelated_content(self):
        report = Report([Entry("其他", "any", "data", "secret")], complete={"其他"})
        with self.assertRaises(ValueError):
            self.store.save("test", report)
        with self.assertRaises(InterruptedError):
            snapshot.capture(Mock(side_effect=InterruptedError))
        self.assertEqual(self.store.history(), [])
