from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch
import json
import os

from src.assistant.catalog import Context
from src.assistant.tasks import Session,Journal,step
from src.assistant.builtin import build
from src.assistant.exchange import transform
from src.assistant.outputs import verified_files


class Revisions(TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.catalog = build()
        self.db = Journal(self.root/"db")
        self.task = Session.create(self.db,self.catalog,"准备资料")
        self.a = self.root/"项目甲.html"
        self.b = self.root/"项目乙.html"
        self.a.write_bytes(b"<p>first</p>")
        self.b.write_bytes(b"<p>second</p>")

    def run_step(self,key,paths,reuse=0,required="",cap=100000):
        self.task = Session(self.db,self.catalog,self.db.load(self.task.s["id"]))
        args = {"maximum":cap} if key=="checked_zip" else {}
        self.task.plan([step(key,args)])
        self.task.perform(Context(self.root,inputs=paths,destination=self.root,
                                  reuse_result=reuse,text=required))
        return self.task.s["results"][-1]

    def test_partial_and_reorder(self):
        old = self.run_step("page_text",(self.a,self.b))
        self.a.write_bytes(b"<p>changed</p>")
        with patch("src.assistant.exchange.transform",wraps=transform) as render:
            new = self.run_step("page_text",(self.b,self.a),1)
            self.assertEqual(render.call_count,1)
        self.assertEqual(new["metrics"]["reused"],1)
        self.assertEqual([p.read_bytes() for p in verified_files(new["receipt"])],[b"second",b"changed"])
        self.assertEqual(verified_files(old["receipt"])[0].read_bytes(),b"first")
        payload = json.dumps(self.task.payload(),ensure_ascii=False)
        self.assertNotIn("项目甲",payload)
        self.assertNotIn("versions",payload)

    def test_changed_output_and_incompatible_selection(self):
        old = self.run_step("page_text",(self.a,))
        verified_files(old["receipt"])[0].write_bytes(b"corrupt")
        self.assertEqual(self.run_step("page_text",(self.a,),1)["status"],"failed")
        self.assertEqual(self.run_step("page_links",(self.a,),1)["status"],"failed")
        self.assertEqual(len(list(self.root.glob("ICT-*"))),1)

    def test_word(self):
        p = self.root/"正文.md"
        p.write_text("# 周报\n课程",encoding="utf8")
        old = self.run_step("word_layout",(p,))
        with patch("src.study.office.word",side_effect=AssertionError):
            new = self.run_step("word_layout",(p,),1)
        self.assertEqual(new["metrics"]["reused"],1)
        self.assertEqual(new["receipt"]["files"],old["receipt"]["files"])

    def test_archive_rechecks_current_requirements(self):
        self.a.write_bytes(os.urandom(3000))
        old = self.run_step("checked_zip",(self.a,self.b),required="项目甲")
        with patch("src.desk.materials.pack",side_effect=AssertionError):
            new = self.run_step("checked_zip",(self.b,self.a),1,"项目乙")
            self.assertEqual(new["metrics"]["reused"],1)
            self.assertEqual(new["receipt"]["files"],old["receipt"]["files"])
            self.assertEqual(self.run_step("checked_zip",(self.a,self.b),1,"不存在")["status"],"failed")
            self.assertEqual(self.run_step("checked_zip",(self.a,self.b),1,"项目乙",1024)["status"],"failed")
        self.b.write_bytes(b"replacement")
        changed = self.run_step("checked_zip",(self.a,self.b),1,"项目乙")
        self.assertEqual(changed["metrics"]["reused"],0)
        self.assertNotEqual(changed["receipt"]["files"],old["receipt"]["files"])
