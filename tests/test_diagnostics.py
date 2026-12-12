"""One smoke pass per diagnostic path. No real desktop, external request or model."""
from pathlib import Path
import tempfile
import unittest

from src.diagnostics import Scope, advise, collect, draft, earlier, route
from src.memory_workflow import MemoryStore
from src.software_inventory import SoftwareLog


class Diagnostics(unittest.TestCase):
    def test_app_filter_retest_and_software(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "software.sqlite3"
            SoftwareLog(path).audit("版本变化", "Sample Pro", "1 → 2")
            self.assertEqual(route("sample.exe 刚刚又闪退了"), "app")
            self.assertIsNone(route("安装MOD后闪退"))
            scope = Scope("app", "sample.exe")
            rows = [dict(number=n, app=name, module="private.dll", code="c0000005", time="10:00")
                    for n, name in enumerate(("Sample.exe", "Other.exe"))]
            data = {"crash": rows, "resource": dict(cpu=3, memory=96, available=0.4),
                    "disk": dict(free=20, percent=10)}
            first = collect(scope, data.__getitem__, path)
            self.assertIn("Sample Pro", first.render())
            self.assertNotIn("Other.exe", first.render())
            rows.append(dict(rows[0], number=3))
            second = collect(scope, data.__getitem__, path, first)
            self.assertIn("多出 1 条", second.render())
            self.assertNotIn("private.dll", str(second.payload("打不开")))
            self.assertNotIn("Sample Pro", str(second.payload("打不开")))

    def test_network_opt_in_and_retest(self):
        calls = []

        def read(key):
            calls.append(key)
            return [{"v4": "LocalNetwork", "v6": "NoTraffic"}] if key == "network" else dict(dns=True, status=0)

        self.assertEqual(route("我上不了网"), "network")
        offline = collect(Scope("network"), read)
        self.assertEqual(calls, ["network"])
        online = Scope("network", web=True)
        with self.assertRaises(ValueError):
            collect(online, read, previous=offline)
        self.assertNotIn("web", calls)
        first = collect(online, read)
        self.assertIn("未取得 HTTPS 响应", first.render())
        second = collect(online, lambda k: read(k) if k != "web" else dict(dns=True, status=200), previous=first)
        self.assertIn("0 → 200", second.render())

    def test_partial_probes_and_advice(self):
        def read(key):
            if key == "device":
                return [dict(code=22, name="private audio", kind="Audio")]
            if key == "temperature":
                return None
            raise PermissionError("not accessible")

        result = collect(Scope("general"), read)
        self.assertIn("已禁用", result.render())
        self.assertIn("检查失败", result.render())
        self.assertNotIn("private audio", str(result.payload("耳机失灵")))
        answer = advise(result, "耳机失灵", lambda _: dict(evidence=3, reason="核对设备", question="以前是否禁用？"))
        self.assertIn("设备管理器", answer)
        with self.assertRaises(ValueError):
            advise(result, "耳机失灵", lambda _: dict(evidence=100, reason="a", question="b"))

    def test_optional_diagnostic_memory(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "memory.sqlite3"
            report = collect(Scope("device"), lambda _: [])
            store = MemoryStore(path, lambda _: [1, 0], embedding_model="test")
            store.save(draft(report, "耳机没声音", "换接口后有声音"))
            self.assertIn("换接口后有声音", earlier(path, report.scope)[0])
            self.assertEqual(earlier(path, Scope("network")), [])
