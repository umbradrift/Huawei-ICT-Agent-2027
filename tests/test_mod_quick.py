import io
import json
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
from zipfile import ZipFile, ZipInfo

from src.mods.batch import Batch
from src.mods.layouts import GAMES, INDEX, classify, unpack
from src.mods.quick import Tools, describe, save_profile, load_profile, manager_archive
from src.mods.sources import external_page, thunder_project
from src.search_audit import SearchAuditAgent, AuditedSearch, SearchResult


def archive(contents):
    data = io.BytesIO()
    with ZipFile(data, "w") as z:
        for k, v in contents.items():
            z.writestr(k, v)
    return data.getvalue()


def thunder(pin, deps=(), files=None):
    _, name, version = pin.split("-")
    return archive({"manifest.json": json.dumps(dict(name=name, version_number=version, dependencies=deps)),
                    **(files or {name + ".dll": "test fixture"})})


def farm(name, version="1.0", deps=(), **more):
    return {"nested/" + name + "/manifest.json": json.dumps(dict(
        UniqueID=name, Version=version, Dependencies=deps, **more)), "nested/" + name + "/data.txt": version}


class QuickTests(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.base = Path(temp.name)
        self.cache = self.base / "cache"
        self.urls = []
        self.packages = {}
        self.game("lethal-company")
        self.lib = "Base-Lib-1.0.0"
        self.first = "Demo-Alpha-2.0.0"
        self.second = "Demo-Beta-3.0.0"
        self.packages[self.first] = thunder(self.first, [self.lib])
        self.packages[self.second] = thunder(self.second, [self.lib])
        self.packages[self.lib] = thunder(self.lib)

    def game(self, key, loader=True):
        self.root = self.base / key
        self.root.mkdir()
        self.write(GAMES[key][1][0], b"fake client")
        if key in INDEX["games"] and loader:
            self.write("BepInEx/core/BepInEx.dll", b"external loader")
        if key == "stardew-valley":
            self.write("StardewModdingAPI.exe", b"existing")
        self.host = Batch(self.root, self.cache, fetch=self.fetch)

    def write(self, path, data):
        dest = self.root / path
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(data)
        return dest

    def local(self, name, contents):
        path = self.base / (name + ".zip")
        path.write_bytes(archive(contents))
        return path

    def fetch(self, url, limit):
        self.urls.append(url)
        return self.packages[url.split("/")[-1][:-4]]

    def install(self):
        plan = self.host.install_mods(packages=[self.first, self.second], online=True)
        self.host.apply(plan["revision"])
        return plan

    def test_rule_coverage(self):
        self.assertEqual(len(INDEX["games"]), 186)
        for game in INDEX["games"]:
            with self.subTest(game=game):
                mod = classify(self.packages[self.lib], game, self.lib, 9999)[0]
                self.assertTrue(next(iter(mod["files"])).startswith("BepInEx/plugins/"))

    def test_batch_one_call_and_cache(self):
        tools = Tools(self.host, candidates=[self.first, self.second], online=True)
        plan = tools.run("添加两个", lambda _: dict(tool="install_mods", packages=[self.first, self.second]),
                         review=lambda _: True)
        self.assertEqual(len(plan["changes"]), 3)
        self.assertEqual(len(self.urls), 3)
        self.assertFalse((self.root / "BepInEx/plugins").exists())
        self.assertIn("base-lib", describe(plan))
        with self.assertRaises(ValueError):
            self.host.apply("unapproved")
        plan["changes"].clear()
        self.assertEqual(self.host.apply(plan["revision"]), 3)
        self.assertEqual(self.host.check()["changed"], [])
        self.assertEqual(self.host.apply(self.host.engine.undo()["revision"]), 3)
        self.install()
        self.assertEqual(len(self.urls), 3)

    def test_required_and_vanilla(self):
        self.install()
        for action in ("disable_mods", "uninstall_mods"):
            with self.assertRaisesRegex(ValueError, "前置"):
                self.host.change(action, ["base-lib"])
        plan = self.host.change("restore_vanilla")
        self.host.apply(plan["revision"])
        self.assertFalse(any(v[1] for v in self.host.inventory()["managed"].values()))
        self.assertEqual((self.root / "BepInEx/core/BepInEx.dll").read_bytes(), b"external loader")
        self.host.apply(self.host.profile(1)["revision"])
        self.assertTrue(all(v[1] for v in self.host.inventory()["managed"].values()))

    def test_disable_enable_uninstall(self):
        self.install()
        for action in ("disable_mods", "enable_mods", "uninstall_mods"):
            self.host.apply(self.host.change(action, ["demo-alpha"])["revision"])
        self.assertEqual(set(self.host.inventory()["managed"]), {"demo-beta", "base-lib"})

    def test_new_missing_file(self):
        p = self.install()
        path = self.root / p["changes"][0][0]
        path.unlink()
        self.assertEqual(len(self.host.check()["changed"]), 1)
        self.host.apply(self.host.repair_missing()["revision"])
        self.assertTrue(path.exists())
        self.host.apply(self.host.engine.undo()["revision"])
        self.assertFalse(path.exists())

    def test_external_edits_not_overwritten(self):
        p = self.install()
        path = self.write(p["changes"][0][0], b"user")
        with self.assertRaises(ValueError):
            self.host.engine.undo()
        with self.assertRaises(ValueError):
            self.host.change("restore_vanilla")
        self.assertEqual(path.read_bytes(), b"user")

    def test_concurrent_change_and_duplicate_approval(self):
        t = self.host.install_mods(packages=[self.first], online=True)
        other = Batch(self.root, self.cache, fetch=self.fetch)
        plan = other.install_mods(packages=[self.first], online=True)
        self.host.apply(t["revision"])
        with self.assertRaises(ValueError):
            other.apply(plan["revision"])
        with self.assertRaises(ValueError):
            self.host.apply(t["revision"])

    def test_rollback_on_io_failure(self):
        plan = self.host.install_mods(packages=[self.first], online=True)
        engine = self.host.engine
        write = engine._write
        def fail(name, old, new):
            if new and name == plan["changes"][1][0]:
                raise OSError("simulated")
            write(name, old, new)
        with patch.object(engine, "_write", fail), self.assertRaises(OSError):
            self.host.apply(plan["revision"])
        self.assertEqual(engine.snapshot(), (0, {}))
        self.assertTrue(all(not (self.root / p).exists() for p, _, _ in plan["changes"]))

    def test_interrupted_install_resume(self):
        plan = self.host.install_mods(packages=[self.first], online=True)
        engine = self.host.engine
        with sqlite3.connect(engine.db) as db:
            db.execute("INSERT INTO history(status,plan) VALUES ('writing',?)", (json.dumps(plan),))
        db.close()
        engine._write(*plan["changes"][0])
        new = Batch(self.root, self.cache)
        with self.assertRaisesRegex(ValueError, "中断"):
            new.inventory()
        self.assertTrue(new.engine.recover())
        self.assertFalse((self.root / plan["changes"][0][0]).exists())
        self.assertFalse(new.engine.recover())

    def test_dependency_collision(self):
        self.packages[self.second] = thunder(self.second, ["Base-Lib-9.0.0"])
        with self.assertRaisesRegex(ValueError, "版本冲突"):
            self.host.install_mods(packages=[self.first, self.second], online=True)
        self.assertFalse((self.root / "BepInEx/plugins").exists())

    def test_profile_exchange(self):
        plan = self.install()
        path = self.base / "plan.json"
        save_profile(self.host, path)
        self.assertNotIn(str(self.root), path.read_text())
        self.host.apply(self.host.engine.undo()["revision"])
        self.assertEqual(load_profile(self.host, path)["after"], plan["after"])

    def test_reject_untrusted_paths(self):
        for name in ("../etc/x", "/files/z", "Mods/C:/x", "con.txt", "x. /foo", "a\\b",
                     "x/evil.exe", "x/link.lnk", "external:ads"):
            with self.subTest(name=name), self.assertRaises(ValueError):
                unpack(archive({name: b"no"}))
        with self.assertRaises(ValueError):
            unpack(archive({"One": "1", "one": "2"}))
        with self.assertRaises(ValueError):
            unpack(archive({"one": "22"}), 1)
        link = ZipInfo("x")
        link.external_attr = 0o120777 << 16
        with self.assertRaises(ValueError):
            unpack(archive({link: "/path"}))

    def test_symlink_and_drift(self):
        p = self.host.install_mods(packages=[self.first], online=True)
        dest = self.root / "BepInEx/plugins"
        dest.symlink_to(self.base)
        with self.assertRaises(ValueError):
            self.host.apply(p["revision"])
        self.assertFalse((self.base / "Demo-Alpha").exists())

    def test_stale_plan(self):
        p = self.host.install_mods(packages=[self.first], online=True)
        self.write(p["changes"][0][0], b"user")
        with self.assertRaisesRegex(ValueError, "过期"):
            self.host.apply(p["revision"])

    def test_manifest_multi_update(self):
        self.game("stardew-valley")
        f = self.local("mods", {**farm("Base"), **farm("demo", deps=[{"UniqueID": "Base", "MinimumVersion": "1.0"}])})
        plan = self.host.install_mods([f])
        self.host.apply(plan["revision"])
        config = self.write("Mods/demo/config.json", b"existing")
        update = self.local("new", {**farm("demo", "2.0"), "nested/demo/config.json": "default"})
        with self.assertRaisesRegex(ValueError, "更新"):
            self.host.install_mods([update])
        self.host.apply(self.host.install_mods([update], update=True)["revision"])
        self.assertEqual((self.root / "Mods/demo/data.txt").read_text(), "2.0")
        self.assertEqual(config.read_bytes(), b"existing")
        self.host.apply(self.host.engine.undo()["revision"])
        self.assertEqual((self.root / "Mods/demo/data.txt").read_text(), "1.0")

    def test_missing_content_pack(self):
        self.game("stardew-valley")
        mod = self.local("mods", farm("demo", ContentPackFor={"UniqueID": "foo.required"}))
        with self.assertRaisesRegex(ValueError, "foo.required"):
            self.host.install_mods([mod])
        self.write("Mods/Real/manifest.json", b'{"UniqueID":"foo.required","Version":"3.0"}')
        self.assertIn("demo", self.host.install_mods([mod])["after"])

    def test_rimworld_dependencies(self):
        self.game("rimworld")
        f = self.local("mods", {"folder/About/About.xml": "<ModMetaData><packageId>abc.test</packageId>"
              "<loadAfter><li>ludeon.rimworld</li></loadAfter></ModMetaData>"})
        t = self.host.install_mods([f])
        self.assertIn("loadAfter", describe(t))
        self.assertEqual(t["changes"][0][0], "Mods/abc.test/About/About.xml")

    def test_skyrim_handoff(self):
        self.game("skyrim-se")
        f = self.local("mod", {"Data/Textures/sky.dds": "fixture", "Data/Test.esp": "fixture"})
        plan = self.host.install_mods([f])
        output = self.base / "output.zip"
        manager_archive(self.host, plan, output)
        with ZipFile(output) as z:
            self.assertEqual(set(z.namelist()), {"Textures/sky.dds", "Test.esp"})
        with self.assertRaisesRegex(ValueError, "FOMOD"):
            self.host.install_mods([self.local("x", {"fomod/ModuleConfig.xml": "fixture"})])

    def test_2077(self):
        self.game("cyberpunk-2077")
        f = self.local("skin", {"skin.archive": "asset", "r6/scripts/demo/script.reds": "fixture"})
        p = self.host.install_mods([f])
        self.assertEqual([x[0] for x in p["changes"]], ["archive/pc/mod/skin.archive", "r6/scripts/demo/script.reds"])
        with self.assertRaisesRegex(ValueError, "REDmod"):
            self.host.install_mods([self.local("red", {"mods/Example/info.json": "test"})])

    def test_bepinex_special_routes(self):
        m = thunder(self.first, files={"x.mm.dll": "1", "config/p.cfg": "2", "BepInEx/SlimVML/x": "3"})
        p = classify(m, "valheim", self.first, 9999)[0]
        self.assertEqual(set(p["files"]), {"BepInEx/monomod/Demo-Alpha/x.mm.dll",
                                          "BepInEx/config/p.cfg", "BepInEx/SlimVML/Demo-Alpha/x"})

    def test_forbid_core(self):
        with self.assertRaisesRegex(ValueError, "核心"):
            classify(thunder(self.first, files={"core/x.dll": "0"}), self.host.game, self.first, 9999)

    def test_no_arbitrary_model_tools(self):
        tools = Tools(self.host)
        for tool in ("apply", "launch", "shell", "download", "recover"):
            with self.assertRaises(ValueError):
                tools.call(dict(tool=tool))
        with self.assertRaises(ValueError):
            tools.call(dict(tool="install_mods", packages=[self.first]))
        self.assertEqual(self.urls, [])

    def test_audit_block_then_retry(self):
        outcome = iter(["true", "false"])
        auditor = SearchAuditAgent(lambda _: '{"contains_instruction":' + next(outcome) + '}')
        result = SearchResult("https://thunderstore.io/c/lethal-company/p/Demo/Alpha/2.0.0/", "x", "private")
        tools = Tools(self.host, online=True, search=AuditedSearch(lambda _: [result], auditor))
        action = dict(tool="search", text="Alpha")
        self.assertEqual(tools.call(action), {"error": "搜索结果不安全"})
        self.assertFalse(tools.allowed)
        self.assertEqual(tools.call(action), {"projects": [self.first]})

    def test_providers(self):
        url = "https://www.nexusmods.com/stardewvalley/mods/2400"
        with patch.dict("os.environ", ICT_NEXUS_API_KEY="test"):
            result = external_page(url, "stardew-valley", lambda u, n, token:
                    '{"files":[{"category_name":"MAIN","file_id":12,"version":"2.4"}]}')
            self.assertEqual(result[1], [(12, "2.4")])
        with self.assertRaises(ValueError):
            external_page(url, "valheim")
        with self.assertRaises(ValueError):
            thunder_project("https://thunderstore.io/c/valheim/p/Demo/Alpha/", "lethal-company")

    def test_unsupported_game(self):
        with self.assertRaises(ValueError):
            Batch(self.root, self.cache, "skyrim-se")

    def test_unfamiliar_game_recipe_is_scoped(self):
        from src.mods import adapt
        root = self.base / "NewGame"
        (root / "Mods").mkdir(parents=True)
        (root / "Test.exe").touch()
        auditor = SearchAuditAgent(lambda _: '{"contains_instruction":false}')
        result = SearchResult("https://example.org/guide", "Guide", "Mods assets")
        search = AuditedSearch(lambda _: [result], auditor)
        with self.assertRaises(ValueError):
            adapt.propose("Test", search, lambda _: dict(recipe="assets", source=0, path="external"))
        rule = adapt.propose("Test", search, lambda _: dict(recipe="assets", source=0))
        rule["marker"] = "Test.exe"
        adapt.remember(self.cache, root, rule)
        batch = Batch(root, self.cache)
        f = self.local("季节包", {"sky.png": "sample"})
        p = batch.install_mods([f])
        self.assertFalse((root / "Mods/季节包").exists())
        batch.apply(p["revision"])
        self.assertTrue((root / "Mods/季节包/sky.png").is_file())
        with self.assertRaises(ValueError):
            batch.install_mods([self.local("wrong", {"plugin.dll": "sample"})])

    def test_shared_loader_requires_exact_pin_hash(self):
        with self.assertRaisesRegex(ValueError, "SHA-256"):
            classify(thunder("BepInEx-BepInExPack-5.4.2100"), "lethal-company",
                     "BepInEx-BepInExPack-5.4.2100", 9999)

    def test_updates_and_enable_closure(self):
        self.install()
        self.host.apply(self.host.change("restore_vanilla")["revision"])
        plan = self.host.change("enable_mods", ["demo-alpha"])
        self.host.apply(plan["revision"])
        self.assertTrue(self.host.inventory()["managed"]["base-lib"][1])
        self.assertFalse(self.host.inventory()["managed"]["demo-beta"][1])
        def mock(url, limit):
            project = "-".join(url.rstrip("/").split("/")[-2:])
            key = next(k for k in self.packages if k.startswith(project + "-"))
            return json.dumps({"latest": {"full_name": key}}).encode()
        self.host.source.fetch = mock
        self.assertEqual(self.host.update_all()["changes"], [])

    def test_missing_unchanged_dependency_at_apply(self):
        self.install()
        plan = self.host.change("disable_mods", ["demo-alpha"])
        (self.root / "BepInEx/plugins/Base-Lib/Lib.dll").unlink()
        with self.assertRaisesRegex(ValueError, "已变化"):
            self.host.apply(plan["revision"])

    def test_smapi_duplicate_and_declared_minimum(self):
        self.game("stardew-valley")
        f = self.local("mods", {**farm("Base"), **farm("demo", deps=[{"UniqueID": "Base", "MinimumVersion": "2.0"}])})
        with self.assertRaisesRegex(ValueError, "2.0"):
            self.host.install_mods([f])
        self.write("Mods/Existing/manifest.json", b'{"UniqueID":"base","Version":"2.1"}')
        with self.assertRaisesRegex(ValueError, "外部"):
            self.host.install_mods([f])

    def test_reenable_from_exact_id_restores_shared_dependency(self):
        self.install()
        self.host.apply(self.host.change("restore_vanilla")["revision"])
        plan = self.host.install_mods(packages=[self.first], online=True)
        self.host.apply(plan["revision"])
        self.assertTrue(self.host.inventory()["managed"]["base-lib"][1])
        self.assertEqual(len(self.urls), 3)

    def test_non_ascii_asset_package(self):
        self.game("cyberpunk-2077")
        p = self.host.install_mods([self.local("画质 改进", {"skin.archive": "sample"})])
        self.host.apply(p["revision"])
        self.assertEqual((self.root / "archive/pc/mod/skin.archive").read_text(), "sample")

    def test_changed_config_is_preserved_on_removal(self):
        self.game("stardew-valley")
        f = self.local("season", {**farm("season"), "nested/season/config.json": "{}"})
        plan = self.host.install_mods([f])
        self.host.apply(plan["revision"])
        config = self.write("Mods/season/config.json", b'{"changed":true}')
        plan = self.host.change("uninstall_mods", ["season"])
        self.host.apply(plan["revision"])
        self.assertEqual(config.read_text(), '{"changed":true}')
        self.assertFalse((config.parent / "manifest.json").exists())

    def test_denied_dependency_dll_is_never_deployable(self):
        tools = Tools(self.host, candidates=[self.first], online=True)
        reviews = []

        def review(ticket):
            reviews.append(ticket)
            self.assertFalse(self.host.engine.pending)
            return False

        def decide(context):
            if not context["recent"]:
                return dict(tool="install_mods", packages=[self.first])
            self.assertEqual(context["recent"][0]["status"], "user_denied")
            return dict(tool="check")

        result = tools.run("添加模组", decide, review=review)
        self.assertEqual(result["changed"], [])
        self.assertEqual(len(reviews), 1)
        self.assertIn("Lib.dll", reviews[0].local_details)
        self.assertFalse(self.host.engine.pending)
        self.assertFalse((self.root / "BepInEx/plugins").exists())

    def test_uninstall_denied_does_not_change_inventory(self):
        self.install()
        before = self.host.inventory()
        actions = iter([dict(tool="uninstall_mods", ids=["demo-alpha"]), dict(tool="ask", text="保留吗？")])
        result = Tools(self.host).run("移除", lambda _: next(actions), review=lambda _: False)
        self.assertEqual(result["question"], "保留吗？")
        self.assertFalse(self.host.engine.pending)
        self.assertEqual(self.host.inventory(), before)
