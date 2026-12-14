from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
from uuid import uuid4
import unittest

from src.assistant.builtin import build
from src.assistant.catalog import Context
from src.assistant.exchange import CARDS, READ_ONLY, page
from src.assistant.outputs import verified_files
from src.assistant.tasks import Journal, Session
from src.desk.planning import propose


class Exchange(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.catalog = build()
        self.doc = self.file("我的笔记.md","# 学习\n请于周一提交项目。“向量库” AgentArts 资料。")
        self.a = self.file("旧.csv","学号,值\n001,一\n002,二")
        self.b = self.file("新.csv","学号,值\n001,三\n003,=SUM(1)")
        self.html = self.file("网页.html",'''<html><script>BAD</script><p>正文</p>
        <a href="https://example.com/doc?q=BAD#secret">文档</a>
        <a href="javascript:BAD">坏链接</a>
        <input name="姓名" required value="BAD"><input type="password" name="BAD">
        <textarea>BAD</textarea><table><tr><th>学号</th></tr><tr><td>=1+1</td></tr></table></html>''')

    def file(self,name,data):
        path = self.root/name
        path.write_bytes(data.encode() if isinstance(data,str) else data)
        return path

    def tool(self,key,*files):
        ctx = Context(self.root,inputs=files,destination=self.root,token=uuid4().hex)
        out = self.catalog.execute(key,{},ctx)
        self.assertEqual(out.status,"ok")
        self.assertNotIn("我的笔记",out.fact)
        if key in READ_ONLY:
            self.assertFalse(out.receipt)
            return out.local
        return verified_files(out.receipt)

    def test_align(self):
        from src.assistant.exchange import table
        folder = self.root/"new"
        folder.mkdir()
        right = self.file("new/旧.csv","值,编号\n=SUM(1),003\n三,001")
        ctx = Context(self.root,inputs=(self.a,right),destination=self.root,
                      text=("学号","编号"),token=uuid4().hex)
        result = self.catalog.execute("key_align",{},ctx)
        self.assertEqual(result.metrics["conflicts"],1)
        self.assertEqual(result.metrics["matched"],1)
        out, = verified_files(result.receipt)
        rows = table(out.name,out.read_bytes())
        self.assertEqual([r[:3] for r in rows[1:]],
                         [("001","两表","值"),("002","仅左",""),("003","仅右","")])
        self.assertEqual(rows[-1][-2],"=SUM(1)")
        right.write_text("值,编号\n1,001\n2,001",encoding="utf8")
        conflict = self.catalog.execute("key_align",{},ctx)
        self.assertEqual(conflict.status,"missing")
        self.assertFalse(conflict.receipt)
        ctx.text = ("不存在","编号")
        self.assertIn("缺少列",self.catalog.execute("key_align",{},ctx).local)

    def test_office(self):
        from docx import Document
        doc, = self.tool("word_layout",self.doc)
        self.assertIn("学习","".join(p.text for p in Document(doc).paragraphs))
        for key,expected in [("todo_extract","周一"),("doc_terms","agentarts"),("doc_outline","学习")]:
            p, = self.tool(key,self.doc)
            self.assertIn(expected,p.read_text())
        self.assertIn("学习",self.tool("doc_outline",doc)[0].read_text())
        self.assertIn("汉字",self.tool("doc_stats",self.doc))
        slides, = self.tool("slides_build",self.doc)
        restyled, = self.tool("slides_style",slides)
        self.assertIn("周一",self.tool("slides_notes",restyled)[0].read_text())

    def test_sheet(self):
        from openpyxl import load_workbook
        for key,expected in [("sheet_join",5),("sheet_diff",5),("sheet_summary",4)]:
            book = load_workbook(self.tool(key,self.a,self.b)[0])
            self.assertEqual(book.active.max_row,expected)
            self.assertFalse(any(c.data_type=="f" for row in book.active for c in row))
            book.close()
        self.assertIn("空值 0",self.tool("sheet_audit",self.a))
        self.assertEqual(load_workbook(self.tool("sheet_clean",self.b)[0]).active["A2"].value,"001")
        with self.assertRaises(ValueError):
            self.tool("sheet_diff",self.a,self.file("坏.csv","学号,值\n1,2\n1,3"))

    def test_html(self):
        from openpyxl import load_workbook
        for key,expected in [("page_text","正文"),("page_links","https://example.com/doc"),("page_fields","姓名 · 必填")]:
            body = self.tool(key,self.html)[0].read_text()
            self.assertNotIn("BAD",body)
            self.assertIn(expected,body)
        self.assertEqual(load_workbook(self.tool("page_tables",self.html)[0]).active["A2"].data_type,"s")
        with self.assertRaises(ValueError):
            page("page_tables",b"<table><tr><td colspan=2>bad</td></tr></table>")

    def test_photos(self):
        from PIL import Image,PngImagePlugin
        stream = BytesIO()
        meta = PngImagePlugin.PngInfo()
        meta.add_text("Location","private")
        Image.new("RGB",(10,10),"red").save(stream,"PNG",pnginfo=meta)
        original = self.file("测试.png",stream.getvalue())
        with Image.open(self.tool("photo_clean",original)[0]) as im:
            self.assertNotIn("Location",im.info)
        with Image.open(self.tool("photo_grid",original)[0]) as im:
            self.assertEqual(im.size,(1000,210))

    def test_pdf(self):
        from pypdf import PdfWriter,PdfReader
        pdf = PdfWriter()
        for i in range(2):
            pdf.add_blank_page(200,300)
        buf = BytesIO()
        pdf.write(buf)
        original = self.file("a.pdf",buf.getvalue())
        self.assertIn("页 2",self.tool("pdf_audit",original))
        pages = self.tool("pdf_split",original)
        self.assertEqual(len(pages),2)
        self.assertEqual(PdfReader(self.tool("pdf_rotate",pages[0])[0]).pages[0].rotation,90)

    def test_manifest(self):
        clone = self.file("副本.md",self.doc.read_bytes())
        self.assertIn("副本.md",self.tool("same_files",self.doc,clone))
        self.assertIn(self.doc.name,self.tool("manifest",self.doc)[0].read_text())

    def test_handoff(self):
        s = Session.create(Journal(self.root/"db"),self.catalog,"提取网页表格，再清洗表格，然后分组汇总")
        plan = propose(s)
        self.assertEqual([p["source"] for p in plan],[0,1,2])
        s.plan(plan)
        for i in range(3):
            s.perform(Context(self.root,inputs=(self.html,) if not i else (),destination=self.root))
            self.assertEqual(s.s["results"][-1]["status"],"ok")
        self.assertEqual(len(s.s["results"]),3)

    def test_cues(self):
        db = Journal(self.root/"db")
        for key,(title,*_) in CARDS.items():
            with self.subTest(key=key):
                s = Session.create(db,self.catalog,title)
                self.assertEqual(propose(s)[0]["tool"],key)
                s.note("不要"+title)
                self.assertNotIn(key,[p["tool"] for p in propose(s)])

    def test_resume_and_evidence(self):
        from src.desk.intent import finish_issue
        from src.desk.objectives import local_evidence
        s = Session.create(Journal(self.root/"db"),self.catalog,"提取网页表格，再清洗表格，然后分组汇总")
        s.plan(propose(s)[:1])
        s.perform(Context(self.root,inputs=(self.html,),destination=self.root))
        s = Session(s.db,self.catalog,s.db.load(s.s["id"]))
        self.assertTrue(finish_issue(s.s,[1]))
        tail = propose(s)
        self.assertEqual([p["source"] for p in tail],[1,2])
        s.plan(tail)
        for _ in tail:
            s.perform(Context(self.root,destination=self.root))
        self.assertEqual(local_evidence(s.s),[1,2,3])
        self.assertTrue(finish_issue(s.s,[1,3]))
        self.assertFalse(finish_issue(s.s,[1,2,3]))
        verified_files(s.s["results"][0]["receipt"])[0].write_bytes(b"changed")
        self.assertIn("变更",finish_issue(s.s,[1,2,3]))

    def test_webdesk_receipt(self):
        from types import SimpleNamespace
        from src.desk.planning import handoff
        from src.assistant.outputs import publish
        from src.desk.objectives import local_evidence
        db = Journal(self.root/"db")
        s = Session.create(db,self.catalog,"摘录公开网页，然后生成演示文稿，接着提取讲稿")
        plan = propose(s)
        self.assertEqual([item["tool"] for item in plan],["webdesk","slides_build","slides_notes"])
        s.plan(plan)
        panel = s.handoff(lambda key:SimpleNamespace(publish_callback=None))
        handoff(panel,s,lambda:None)
        ctx = Context(self.root,token=uuid4().hex,destination=self.root)
        panel.publish_callback(publish(ctx,{"web-notes.txt":"本地测试资料。".encode()},"保存摘录"))
        for _ in range(2):
            s.perform(Context(self.root,destination=self.root))
        self.assertEqual(local_evidence(s.s),[1,2,3])
        self.assertIn("本地测试资料",verified_files(s.s["results"][-1]["receipt"])[0].read_text())
        offline = Session.create(db,self.catalog,"不要联网，摘录公开网页，然后生成演示文稿")
        self.assertNotIn("webdesk",[p["tool"] for p in propose(offline)])

    def test_bad_format(self):
        from src.assistant.tasks import step
        s = Session.create(Journal(self.root/"db"),self.catalog,"生成副本")
        with self.assertRaisesRegex(ValueError,"格式"):
            s.plan([step("slides_build"),step("sheet_clean",source=1)])
