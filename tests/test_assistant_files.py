from hashlib import sha256
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
from zipfile import ZipFile

from src.assistant.builtin import build
from src.assistant.catalog import Context
from src.assistant.tasks import Session, Journal, step
from src.assistant.outputs import verified_files, safe_name
from src.assistant.transfer import packed, fetch
from src.software_inventory import App


class Transfers(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.data = self.root/"db"
        self.s = Session.create(Journal(self.data/"tasks.sqlite3"), build(), "处理文件")

    def run_step(self, tool, *files, source=0, expected="ok", text="", **params):
        self.s.plan([step(tool, params, source)])
        self.s.perform(Context(self.data, inputs=files, destination=self.root, root=self.root, text=text))
        row = self.s.s["results"][-1]
        self.assertEqual(row["status"], expected, self.s.private[row["id"]])
        if row["receipt"]:
            return verified_files(row["receipt"])

    def test_find_backup_restore_across_restart_and_withdraw(self):
        path = self.root/"private-作业.txt"
        path.write_text("备份内容", encoding="utf-8")
        self.run_step("find", keyword="作业")
        self.assertEqual(self.s.payload()["results"][0]["file_count"],1)
        bundle, = self.run_step("backup", path, source=1)
        self.assertNotIn("private-", json.dumps(self.s.payload()))
        self.s = Session(self.s.db, build(), self.s.db.load(self.s.s["id"]))
        self.assertEqual(self.s.payload()["results"][0]["file_count"],0)
        restored, = self.run_step("restore", source=2)
        self.assertEqual(restored.read_bytes(), path.read_bytes())
        dest = self.s.undo(2)
        self.assertTrue((Path(dest)/bundle.name).is_file())
        self.assertFalse(bundle.exists())
        self.assertTrue(restored.exists() and path.exists())
        self.assertEqual(self.s.s["state"], "paused")
        self.s.resume()
        with self.assertRaises(ValueError):
            self.s.plan([step("restore",source=2)])

    def test_backup_rejects_changed_search_and_unlisted_files(self):
        path = self.root/"private.sav"
        path.write_bytes(b"original")
        self.run_step("locate_game",kind="saves")
        path.write_bytes(b"changed")
        self.run_step("saves",path,source=1,expected="failed")
        other = self.root/"other.sav"
        other.write_bytes(b"unlisted")
        self.run_step("saves",other,source=1,expected="failed")
        bundle, = self.run_step("saves",path)
        self.assertEqual(bundle.name,"save.zip")
        with ZipFile(bundle) as zip:
            manifest = json.loads(zip.read("manifest.json"))
            self.assertEqual(manifest["kind"],"save")
        with ZipFile(bundle,"w") as zip:
            zip.writestr("manifest.json", json.dumps(manifest))
            zip.writestr("data/private.sav", b"wrong")
        self.run_step("restore",bundle,expected="failed")
        self.run_step("restore",source=4,expected="failed")

    def test_withdraw_blocks_changed_or_extra_output(self):
        path = self.root/"a.txt"
        path.write_bytes(b"a")
        bundle, = self.run_step("backup",path)
        extra = bundle.with_name("extra.txt")
        extra.write_bytes(b"x")
        with self.assertRaises(ValueError):
            self.s.undo(1)
        extra.unlink()
        bundle.write_bytes(b"modified")
        with self.assertRaises(ValueError):
            self.s.undo(1)
        self.assertEqual(self.s.s["results"][0]["status"],"ok")
        self.assertTrue(bundle.exists())

    def test_config_only_creates_comparison(self):
        path = self.root/"settings.ini"
        original = b"[Video]\r\n VSync = 0\r\n"
        path.write_bytes(original)
        a,b = self.run_step("game_config", path, key="VSync", value=1)
        self.assertEqual(a.read_bytes(),original)
        self.assertEqual(b.read_bytes(),original.replace(b"0",b"1"))
        self.assertEqual(path.read_bytes(),original)
        path.write_bytes(original*2)
        self.run_step("game_config", path,key="VSync",value=1,expected="failed")

    def test_archives_and_nested_limits(self):
        path = self.root/"inner.txt"
        path.write_bytes(b"test")
        self.run_step("archives",path,action="pack")
        extracted, = self.run_step("archives",source=1,action="extract")
        self.assertEqual(extracted.read_bytes(),path.read_bytes())
        archive = self.root/"nested.zip"
        archive.write_bytes(packed({"inner.zip":packed({"a.txt":b"ok"})}))
        out, = self.run_step("archives",archive,action="nested")
        self.assertEqual(out.read_bytes(),b"ok")
        archive.write_bytes(packed({"a.zip":packed({"b.zip":archive.read_bytes()})}))
        self.run_step("archives",archive,action="nested",expected="failed")
        for name in ["../outside.txt","a.exe","script.cmd"]:
            with ZipFile(archive,"w") as zip:
                zip.writestr(name,b"x")
            self.run_step("archives",archive,action="extract",expected="failed")
        for name in ["c:/escape", "../file", "/root", "CON.txt", ".a", "a:b", "a\\b"]:
            with self.assertRaises(ValueError):
                safe_name(name)

    def test_block_links(self):
        path = self.root/"target.txt"
        path.write_bytes(b"unchanged")
        link = self.root/"link.txt"
        try:
            link.symlink_to(path)
        except OSError:
            self.skipTest("symlink permission unavailable")
        self.run_step("backup",link,expected="failed")

    @patch("src.assistant.transfer.inventory")
    def test_move_software_list(self,inventory):
        inventory.side_effect = [([App("1","First","v1","vendor","private-path"),App("2","Second")],0),
                                 ([App("1","First","v2","vendor")],0)]
        path, = self.run_step("migration")
        self.assertNotIn("private-path",path.read_text(encoding="utf8"))
        self.run_step("compare_inventory",source=1)
        self.assertIn("未匹配 1 项，版本不同 1 项",self.s.s["results"][-1]["fact"])

    @patch("src.assistant.transfer.fetch",return_value=b"file contents")
    def test_download_then_inspect(self,download):
        digest = sha256(b"file contents").hexdigest()
        self.run_step("download",text=("https://example.invalid", "0"*64),expected="failed")
        path, = self.run_step("download",text=("https://example.invalid", digest))
        self.assertEqual(path.suffix,".download")
        self.run_step("installer",source=2)
        self.assertIn(digest,self.s.private[3])
        self.assertNotIn("example.invalid",json.dumps(self.s.s))

    @patch("src.assistant.transfer.socket.create_connection")
    @patch("src.assistant.transfer.socket.getaddrinfo")
    def test_download_limits(self,dns,conn):
        dns.return_value = [(0,0,0,"",("127.0.0.1",443))]
        for url in ["http://example.invalid","https://name:pw@example.invalid","https://example.invalid"]:
            with self.assertRaises(ValueError):
                fetch(url,Context(self.data))
        conn.assert_not_called()
        dns.return_value = [(0,0,0,"",("1.1.1.1",443))]
        with patch("src.assistant.transfer.ssl.create_default_context"), patch("src.assistant.transfer.HTTPSConnection") as http:
            response = http.return_value.getresponse.return_value
            response.status = 302
            with self.assertRaises(ValueError):
                fetch("https://example.invalid",Context(self.data))
            response.status = 200
            response.read.side_effect = [b"one", b""]
            response.getheader.return_value = "10"
            with self.assertRaises(ValueError):
                fetch("https://example.invalid",Context(self.data))

    def test_three_step_plan_and_crash_after_rename(self):
        path = self.root/"photo.txt"
        path.write_bytes(b"snapshot")
        self.s.plan([step("find", {"keyword":"photo.txt"}),step("backup",source=1),step("restore",source=2)])
        self.s.perform(Context(self.data,root=self.root))
        self.s.perform(Context(self.data,inputs=(path,),destination=self.root))
        self.s = Session(self.s.db, build(), self.s.db.load(self.s.s["id"]))
        self.s.perform(Context(self.data,destination=self.root))
        restored, = verified_files(self.s.s["results"][2]["receipt"])
        self.assertEqual(restored.read_bytes(), b"snapshot")
        with patch.object(self.s,"_complete_withdrawal",side_effect=RuntimeError("interrupted")):
            with self.assertRaises(RuntimeError):
                self.s.undo(3)
        other = Session(self.s.db, build(), self.s.db.load(self.s.s["id"]))
        self.assertEqual(other.s["state"],"verify")
        other.resolve_withdrawal(other.s["withdrawal"])
        self.assertEqual(other.s["results"][2]["status"],"withdrawn")
        self.assertTrue(path.exists())
