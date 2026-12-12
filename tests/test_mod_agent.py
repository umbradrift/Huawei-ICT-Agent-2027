import io
import json
from hashlib import sha512
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import Mock
from zipfile import ZipFile

from src.mod_panel import describe, mod_memory, mod_request
from src.mods.agent import Planner
from src.mods.catalog import Modrinth, Release, fetch
from src.mods.diagnostics import compare_performance, isolation_groups, launch, observe
from src.mods.fabric import matches, read_jar, validate
from src.mods.prism import Prism
from src.mods.solver import Budget, Conflict, solve
from src.mods.task import Journal, ModTask
from src.search_audit import SearchAuditAgent


def jar(key, version="1.0", nested=(), **rules):
    output = io.BytesIO()
    with ZipFile(output, "w") as z:
        children = []
        for i, item in enumerate(nested):
            path = f"META-INF/jars/{i}.jar"
            z.writestr(path, item)
            children.append({"file": path})
        z.writestr("fabric.mod.json", json.dumps(dict(
            id=key, version=version, schemaVersion=1, jars=children, **rules)))
    return output.getvalue()


class Catalog:
    def __init__(self):
        self.index, self.blobs, self.calls = {}, {}, 0

    def add(self, project, key, content, edges=()):
        release = Release(project, key, key, sha512(content).hexdigest(),
                          f"https://cdn.modrinth.com/data/{project}/versions/{key}/file.jar", len(content), edges)
        self.index.setdefault(project, []).append(release)
        self.blobs[key] = content
        return release

    def versions(self, project, game, loader):
        return self.index.get(project, [])

    def search(self, text, game, loader):
        return [{"project": p, "slug": p, "downloads": 3} for p in self.index]

    def download(self, release):
        self.calls += 1
        return self.blobs[release.key]


class ModTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.base = Path(tmp.name)
        self.root = self.base / "instances" / "original"
        self.home = self.root / ".minecraft"
        for sub in ("mods", "config", "saves"):
            (self.home / sub).mkdir(parents=True)
        self.world = self.home / "saves" / "world"
        self.world.write_text("untouched")
        self.config = self.home / "config" / "mod.json"
        self.config.write_text('{"fast":false,"token":"private"}')
        (self.root / "instance.cfg").write_text("PreLaunchCommand=do-not-copy")
        (self.root / "mmc-pack.json").write_text(json.dumps({"components": [
            {"uid": "net.minecraft", "version": "1.21.1"},
            {"uid": "net.fabricmc.fabric-loader", "version": "0.16.9"}]}))
        self.catalog = Catalog()
        self.journal = Journal(self.base / "work")
        self.catalog.add("map", "v2", jar("map", depends={"lib": ">=1.0"}),
                         (("required", "lib", "v1"),))
        self.catalog.add("lib", "v1", jar("lib"))
        self.audit = SearchAuditAgent(lambda _: '{"contains_instruction":false}')

    def task(self, key=None):
        return ModTask(Prism(self.root), self.catalog, self.journal, key)

    def deployed(self):
        task = self.task()
        plan = task.preview({"map": None})
        return task, task.apply(plan["revision"])

    def test_version_predicates(self):
        for rule in (["1.21", "1.21.1"], ">=1.21- <1.21.2-", "1.21.x", "~1.21", "^1.20", "*"):
            self.assertTrue(matches("1.21.1", rule))
        self.assertFalse(matches("1.22", "~1.21.2"))
        self.assertFalse(matches("1.21.1-rc.1", ">=1.21.1"))
        self.assertTrue(matches("1.2.3+build", "1.2.3"))

    def test_embedded_and_conflict(self):
        data = read_jar(jar("pack", nested=[jar("inner")], depends={"inner": "*"},
                            conflicts={"foo": "*"}))
        self.assertEqual(len(validate({"a": data, "b": read_jar(jar("foo"))}, {})), 1)
        with self.assertRaises(Conflict):
            validate({"a": data, "b": read_jar(jar("foo", breaks={"inner": "*"}))}, {})

    def test_backtrack_on_real_manifest_and_pin(self):
        self.catalog.add("extra", "bad", jar("extra", "2", breaks={"map": "*"}))
        self.catalog.add("extra", "good", jar("extra"))
        t = self.task()
        self.assertEqual(t.preview({"extra": None, "map": None})["versions"]["extra"], "good")
        with self.assertRaisesRegex(Conflict, "breaks"):
            t.preview({"extra": "bad", "map": None})

    def test_conflicting_transitive_pins(self):
        self.catalog.add("ui", "front", jar("ui"), (("required", "lib", "v0"),))
        with self.assertRaisesRegex(Conflict, "v0"):
            self.task().preview({"map": None, "ui": None})

    def test_cycle_and_budget(self):
        self.catalog.add("aa", "aa1", jar("aa"), (("required", "bb", None),))
        self.catalog.add("bb", "bb1", jar("bb"), (("required", "aa", None),))
        self.assertEqual(len(self.task().preview({"aa": None})["added"]), 2)
        with self.assertRaisesRegex(ValueError, "预算"):
            solve({"aa": None}, self.catalog.index.get, lambda _: None, budget=Budget(1))

    def test_installed_and_conflicting_release(self):
        (self.home / "mods/lib.jar").write_bytes(self.catalog.blobs["v1"])
        self.catalog.add("ui", "front", jar("ui"), (("incompatible", "lib", None),))
        self.assertEqual(len(self.task().preview({"map": None})["added"]), 1)
        with self.assertRaises(Conflict):
            self.task().preview({"ui": None})

    def test_review_copy_resume_rollback(self):
        t = self.task()
        p = t.preview({"map": None}, changes=[dict(file="config/mod.json", field="fast", value=True)])
        self.assertIn("前置", describe(p))
        self.assertFalse(list(self.root.parent.glob("ICT-*")))
        with self.assertRaises(ValueError):
            t.apply("unknown")
        recovered = self.task(t.task)
        path = recovered.apply(p["revision"])
        self.assertTrue(json.loads((path / ".minecraft/config/mod.json").read_text())["fast"])
        self.assertNotIn("PreLaunch", (path / "instance.cfg").read_text())
        self.assertFalse((path / ".minecraft/saves").exists())
        self.assertFalse(json.loads(self.config.read_text())["fast"])
        self.assertEqual(self.journal.tasks(self.root)[0][0], t.task)
        with self.assertRaises(ValueError):
            recovered.apply(p["revision"])
        self.assertIn("我的世界", mod_memory(recovered).title)
        (path / ".minecraft/saves").mkdir()
        (path / ".minecraft/saves/new").write_text("keep")
        dest = self.task(t.task).rollback(path.name)
        self.assertEqual((dest / ".minecraft/saves/new").read_text(), "keep")
        self.assertFalse(path.exists())
        self.assertEqual(self.world.read_text(), "untouched")
        self.assertFalse(list((self.home / "mods").iterdir()))

    def test_rollback_identity(self):
        t, path = self.deployed()
        with self.assertRaises(ValueError):
            t.rollback("original")
        (path / ".ict-owner").unlink()
        with self.assertRaises(OSError):
            t.rollback(path.name)

    def test_drift_prevents_publish(self):
        t = self.task()
        p = t.preview({"map": None})
        self.config.write_text("{}")
        with self.assertRaises(ValueError):
            t.apply(p["revision"])
        self.assertEqual(list(self.root.parent.iterdir()), [self.root])

    def test_cache_integrity(self):
        t = self.task()
        p = t.preview({"map": None})
        self.task().preview({"map": None})
        self.assertEqual(self.catalog.calls, 2)
        (self.journal.root / p["added"][0]["digest"]).write_bytes(b"tampered")
        with self.assertRaises(ValueError):
            t.apply(p["revision"])

    def test_reject_link_and_unrecognized_layout(self):
        (self.home / "mods/link").symlink_to(self.world)
        with self.assertRaises(ValueError):
            self.task()
        (self.home / "mods/link").unlink()
        (self.home / "mods/native.jar").write_bytes(b"bad")
        with self.assertRaises(ValueError):
            self.task()

    def test_config_scope_and_types(self):
        for key, field, value in [("../instance.cfg", "fast", True), ("config/mod.json", "token", "other"),
                                  ("config/mod.json", "fast", 1)]:
            with self.assertRaises(ValueError):
                self.task().preview({}, changes=[dict(file=key, field=field, value=value)])

    def test_replacement_only_in_copy(self):
        old = self.home / "mods/map.jar"
        old.write_bytes(jar("map", "0.5"))
        t = self.task()
        with self.assertRaisesRegex(Conflict, "重复"):
            t.preview({"map": None})
        p = t.preview({"map": None}, disable=["map"])
        out = t.apply(p["revision"])
        self.assertFalse((out / ".minecraft/mods/map.jar").exists())
        self.assertTrue(old.exists())

    def test_reject_non_cdn_and_corruption(self):
        with self.assertRaises(ValueError):
            fetch("https://example.invalid/1", 10)
        r = self.catalog.index["map"][0]
        with self.assertRaises(ValueError):
            Modrinth(lambda *_: b"tampered").download(r)

    def test_agent_withheld_search_and_no_private_fields(self):
        t = self.task()
        planner = Planner(t, SearchAuditAgent(lambda _: '{"contains_instruction":true}'))
        self.assertEqual(planner.call("search", {"text": "map"}), {"error": "搜索结果不安全"})
        self.assertEqual(planner.call("config", {"index": 0}), {"fast": False})
        for tool in ("apply", "launch", "rollback", "shell", "preview"):
            with self.assertRaises(ValueError):
                planner.call(tool, {"goals": {"map": None}})
        self.assertEqual(self.catalog.calls, 0)

    def test_agent_replans_and_respects_budget(self):
        t = self.task()
        steps = iter([{"tool": "search", "args": {"text": "map"}},
                      {"tool": "preview", "args": {"goals": {"map": "missing"}}},
                      {"tool": "preview", "args": {"goals": {"map": None}}}])
        planner = Planner(t, self.audit)
        plan = planner.run("安装地图", lambda _: next(steps), review=lambda _: True)
        self.assertEqual(len(plan["added"]), 2)
        self.assertFalse(t.published)
        self.assertIn("question", planner.run("中止", lambda _: {"tool": "shell"}, limit=1))
        self.assertEqual(self.journal.events(t.task)[-1][0], "paused")

    def test_logs_launch_and_privacy(self):
        t, path = self.deployed()
        exe = self.base / "prismlauncher.exe"
        exe.touch()
        spawn = Mock()
        launch(t, exe, path.name, spawn=spawn)
        spawn.assert_called_once_with([str(exe), "--launch", path.name], shell=False)
        self.assertEqual(observe(t)["copy"]["status"], "awaiting_new_log")
        logs = path / ".minecraft/logs"
        logs.mkdir()
        (logs / "latest.log").write_text("  - map 1.0\nGame crashed\n[FATAL] map IllegalStateException password=secret")
        result = observe(t)
        self.assertEqual(result["copy"]["loaded"], ["map"])
        self.assertEqual(result["copy"]["status"], "failure_signal")
        self.assertNotIn("secret", str(result))
        next((path / ".minecraft/mods").glob("*.jar")).unlink()
        with self.assertRaises(ValueError):
            launch(t, exe, path.name, spawn=spawn)

    def test_group_keep_and_performance(self):
        t, path = self.deployed()
        self.assertEqual(isolation_groups(Prism(path).inspect(), ["map"]), [[], []])
        sample = dict(status="investigate", game="minecraft", scene="walk", target_fps=90,
                      metric="frame", seconds=20, p99_ms=30, long_frames_per_min=4)
        self.assertEqual(compare_performance(t, sample, {**sample, "p99_ms": 20})["status"], "observed_improvement")

    def test_router(self):
        self.assertTrue(mod_request("给我安装这个 MOD"))
        self.assertFalse(mod_request("如何安装模组？"))
        self.assertFalse(mod_request("游戏为什么卡"))

    def test_resume_after_model_interruption(self):
        t = self.task()
        first = Mock(side_effect=[{"tool": "search", "args": {"text": "map"}}, ValueError("timeout")])
        with self.assertRaises(ValueError):
            Planner(t, self.audit).run("装地图", first)
        resumed = self.task(t.task)
        last = Mock(return_value={"tool": "preview", "args": {"goals": {"map": None}}})
        self.assertEqual(len(Planner(resumed, self.audit).run("装地图", last, review=lambda _: True)["added"]), 2)
        self.assertEqual(last.call_args.args[0]["recent"][0]["tool"], "search")
        self.assertIsNone(self.task(t.task).paused)

    def test_pack_round_trip_does_not_share_user_files(self):
        from src.mods.pack import export_pack, import_pack
        (self.home / "mods/lib.jar").write_bytes(self.catalog.blobs["v1"])
        t = self.task()
        original = t.preview({"map": None})
        pack = export_pack(t, self.base / "test.mrpack")
        with ZipFile(pack) as archive:
            self.assertEqual(archive.namelist(), ["modrinth.index.json"])
            index = json.loads(archive.read("modrinth.index.json"))
            self.assertEqual(len(index["files"]), 2)
            self.assertNotIn("private", str(index))
        self.assertEqual(import_pack(self.task(), pack)["versions"], original["versions"])
        with self.assertRaises(FileExistsError):
            export_pack(t, pack)
        with ZipFile(pack, "a") as archive:
            archive.writestr("overrides/../../test", "invalid")
        with self.assertRaises(ValueError):
            import_pack(self.task(), pack)

    def test_stale_session_cannot_apply_twice(self):
        t = self.task()
        plan = t.preview({"map": None})
        stale = self.task(t.task)
        t.apply(plan["revision"])
        with self.assertRaises(ValueError):
            stale.apply(plan["revision"])

    def test_performance_session_comparison_and_crash_summary(self):
        from src.performance_tuning import TuningLog
        from src.mods.diagnostics import compare_sessions
        t, path = self.deployed()
        tuning = TuningLog(self.base / "perf.db")
        keys = []
        for pid, p99 in ((11, 33), (13, 25)):
            key = tuning.begin("minecraft", pid, "walk", 90, 20, {"abc": 0}, complete=True)
            tuning.collect(key, lambda s: dict(status="investigate", game=s["game"], scene=s["scene"],
                            target_fps=90, metric="frame", seconds=20, p99_ms=p99, long_frames_per_min=4))
            keys.append(key)
        self.assertEqual(compare_sessions(t, tuning, *keys)["status"], "observed_improvement")
        folder = path / ".minecraft/crash-reports"
        folder.mkdir()
        (folder / "crash-sample.txt").write_text("IllegalStateException in map\nprivate-user-data")
        result = observe(t)
        self.assertEqual(result["latest_crash"]["mentions"], ["map"])
        self.assertNotIn("private-user-data", str(result))
        self.assertIn("performance", result)

    def test_bad_manifest_and_launcher_flags_cannot_be_reused(self):
        t, path = self.deployed()
        exe = self.base / "prismlauncher.exe"
        exe.touch()
        spawn = Mock()
        (path / "instance.cfg").write_text("PreLaunchCommand = unexpected")
        with self.assertRaisesRegex(ValueError, "自定义"):
            launch(t, exe, path.name, spawn=spawn)
        (path / "mmc-pack.json").write_text((self.root / "mmc-pack.json").read_text() + " ")
        with self.assertRaisesRegex(ValueError, "清单"):
            launch(t, exe, path.name, spawn=spawn)
        spawn.assert_not_called()

    def test_modrinth_api_filters_and_download(self):
        r = self.catalog.index["map"][0]
        f = dict(primary=True, url=r.url, filename="map.jar", size=r.size, hashes={"sha512": r.digest})
        v = dict(date_published="2026-01-01", game_versions=["1.21.1"], loaders=["fabric"],
                 version_type="release", id=r.key, project_id=r.project, version_number="1.0",
                 files=[f], dependencies=[dict(project_id="lib", dependency_type="required", version_id="v1")])
        data = [v, {**v, "loaders": ["forge"]}, {**v, "version_type": "beta"}, {**v, "game_versions": []}]
        client = Modrinth(lambda url, limit: self.catalog.blobs["v2"] if url == r.url else json.dumps(data))
        options = client.versions("map", "1.21.1", "fabric")
        self.assertEqual(len(options), 1)
        self.assertEqual(options[0].edges, r.edges)
        self.assertEqual(client.download(options[0]), self.catalog.blobs["v2"])

    def test_rejected_prism_plan_cannot_be_restored_as_approved_preview(self):
        t = self.task()
        steps = Mock(side_effect=[{"tool": "search", "args": {"text": "map"}},
                                  {"tool": "preview", "args": {"goals": {"map": None}}},
                                  {"tool": "ask", "args": {"text": "要换一个模组吗？"}}])
        review = Mock(return_value=False)
        result = Planner(t, self.audit).run("安装地图", steps, review=review)
        self.assertIn("question", result)
        self.assertIn("user_denied", steps.call_args.args[0]["recent"][-1]["result"])
        self.assertEqual(review.call_args.args[0].count, 2)
        self.assertIsNone(t.plan)
        self.assertIsNone(self.task(t.task).plan)
