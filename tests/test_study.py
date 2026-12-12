from contextlib import nullcontext
from datetime import date
from email import policy
from email.message import EmailMessage
from email.parser import BytesParser
from io import BytesIO
from pathlib import Path
import json
import os
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import Mock, patch
from uuid import uuid4
import wave
from zipfile import ZipFile

from src.assistant.builtin import build
from src.assistant.catalog import Context
from src.assistant.outputs import inputs, publish, verified_files, withdraw
from src.game_capture_app import CaptureApp
from src.study import TOOLS, batch, communication as comm, office, pdf, requested
from src.study.library import Library, deadlines
from src.study.panel import StudyPanel


class StudyCase(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.ctx = Context(self.root, destination=self.root, token=uuid4().hex)

    def test_routing_and_dispatch(self):
        catalog = build()
        host = Mock()
        for key, (title, _) in TOOLS.items():
            with self.subTest(key=key):
                self.assertEqual(catalog.search(title)["cards"][0]["id"], key)
                self.assertEqual(requested(title), key)
                self.assertEqual(catalog.tools[key].mode, "panel")
                with patch("src.study.panel.StudyPanel") as opened:
                    CaptureApp.open_task_panel(host, "owner", key, title)
                    opened.assert_called_once_with("owner", host.screenshot_panel, key)
        self.assertIsNone(requested("/pc 翻译"))
        self.assertIsNone(requested("游戏翻译"))
        for goal, key in [("帮我把这个PDF重排一下", "pdf"), ("批量转换图片", "batch"),
                          ("把Word文档翻译成英语", "translate"), ("提取截止日期", "courses")]:
            self.assertTrue(CaptureApp.local_request(host, goal))
            host.open_task_panel.assert_called_with(host.chat.window, key, goal)

    def test_no_publication_if_not_approved(self):
        panel = Mock()
        work = Mock()
        with patch("src.study.panel.filedialog.askdirectory", return_value=str(self.root)), \
                patch("src.study.panel.confirm", return_value=False):
            StudyPanel.save(panel, "生成", work, self.ctx)
        work.assert_not_called()
        panel.run.assert_not_called()
        self.assertFalse(list(self.root.iterdir()))

    def test_word_fields_and_preservation(self):
        from docx import Document
        data = office.word("a.md", "# 研究背景\n正文\n## 问题".encode(), "课程报告")
        doc = Document(BytesIO(data))
        self.assertIn("TOC ", doc._element.xml)
        self.assertIn("PAGE", doc.sections[0].footer._element.xml)
        self.assertEqual(doc.paragraphs[2].style.name, "Heading 1")
        self.assertEqual(doc.paragraphs[3].runs[0].font.size.pt, 12)
        doc.add_table(1, 1).cell(0, 0).text = "保留表格"
        before = office.saved(doc)
        with self.assertRaises(ValueError):
            office.word("a.docx", before, "课程报告")
        after = office.word("a.docx", before, "简洁汇报", False)
        self.assertEqual(Document(BytesIO(after)).tables[0].cell(0, 0).text, "保留表格")

    def test_guard(self):
        buf = BytesIO()
        with ZipFile(buf, "w") as archive:
            archive.writestr("word/document.xml", b"<!DOCTYPE x><x/>")
        with self.assertRaises(ValueError):
            office.read_text("file.docx", buf.getvalue())

    def test_table(self):
        from openpyxl import load_workbook
        rows = "学号, 分数 ,备注\n001,60,=1+2\n001,60,=1+2\n002,80,正常\n,,"
        data = office.clean_table("demo.csv", rows.encode())
        wb = load_workbook(BytesIO(data))
        sheet, stats = wb.worksheets
        self.assertEqual(sheet.max_row, 3)
        self.assertEqual(stats["A2"].value, "分数")
        self.assertEqual(sheet["A2"].value, "001")
        self.assertEqual(sheet["C2"].data_type, "s")
        self.assertEqual(stats["D2"].value, "=AVERAGE('清洗结果'!B2:B3)")
        self.assertEqual(stats["G2"].value, 70)
        self.assertEqual(len(stats._charts), 1)
        sheet["B2"] = "=SUM(1,2)"
        with self.assertRaises(ValueError):
            office.clean_table("table.xlsx", office.saved(wb))

    def test_active_worksheet_and_optional_dedup(self):
        from openpyxl import Workbook, load_workbook
        wb = Workbook()
        sheet = wb.create_sheet("成绩")
        for row in [["分数"], [100], [100]]:
            sheet.append(row)
        data = office.clean_table("course.xlsx", office.saved(wb), "成绩", False)
        self.assertEqual(load_workbook(BytesIO(data)).active.max_row, 3)

    def test_ppt_notes_and_restyle(self):
        from pptx import Presentation
        body = "# 算法\n" + "子问题" * 50 + "。\n第二句。\n# 验证\n完成。"
        data = office.deck({"study.md": body.encode()}, "汇报", "课程报告")
        self.assertEqual(len(Presentation(BytesIO(data)).slides), 3)
        self.assertIn("子问题"*50, office.notes(data))
        other = office.restyle(data, "简洁汇报")
        self.assertEqual(office.notes(other), office.notes(data))
        self.assertIn("完成。", office.notes(other))

    def test_pdf_order_and_split(self):
        from pypdf import PdfWriter, PdfReader
        writer = PdfWriter()
        for size in (80, 90, 100):
            writer.add_blank_page(width=size, height=50)
        buf = BytesIO()
        writer.write(buf)
        data = buf.getvalue()
        out = pdf.process(data, "提取重排", "3,1-2")
        pages = PdfReader(BytesIO(out["result.pdf"])).pages
        self.assertEqual([page.mediabox.width for page in pages], [100, 80, 90])
        self.assertEqual(len(pdf.process(data, "拆分", "2-3")), 2)
        for invalid in ("1,1", "0", "3-2", "4", "-1"):
            with self.assertRaises(ValueError):
                pdf.selection(invalid, 3)

    def test_pdf_search_compress(self):
        from pypdf import PdfWriter, PdfReader
        from pypdf.generic import DecodedStreamObject, NameObject, DictionaryObject
        writer = PdfWriter()
        page = writer.add_blank_page(width=400, height=250)
        font = DictionaryObject({NameObject("/Type"): NameObject("/Font"),
                                 NameObject("/Subtype"): NameObject("/Type1"),
                                 NameObject("/BaseFont"): NameObject("/Helvetica")})
        page["/Resources"][NameObject("/Font")] = DictionaryObject({NameObject("/F1"): font})
        stream = DecodedStreamObject()
        stream.set_data(b"BT /F1 20 Tf 22 120 Td (Course 42) Tj ET\n" + b" "*8000)
        page[NameObject("/Contents")] = writer._add_object(stream)
        buf = BytesIO()
        writer.write(buf)
        data = buf.getvalue()
        self.assertIn("course 42", pdf.process(data, "检索", query="COURSE")["pages.txt"].decode())
        result = pdf.process(data, "压缩")["result.pdf"]
        self.assertLess(len(result), len(data))
        self.assertIn("Course", PdfReader(BytesIO(result)).pages[0].extract_text())

    @unittest.skipUnless(shutil.which("tesseract"), "Tesseract required")
    def test_real_ocr(self):
        from PIL import Image, ImageDraw, ImageFont
        page = Image.new("RGB", (1200, 300), "white")
        ImageDraw.Draw(page).text((60, 80), "CLASS NOTES 2026", fill="black",
                                  font=ImageFont.load_default(size=85))
        buf = BytesIO()
        page.save(buf, "PDF")
        text = pdf.process(buf.getvalue(), "OCR", language="eng")["pages.txt"].decode()
        self.assertIn("2026", text)
        page.save(buf := BytesIO(), "PNG")
        self.assertIn("2026", comm.translation_source("x.png", buf.getvalue(), "eng"))

    def test_index_and_remove(self):
        path = self.root/"lecture.txt"
        path.write_text("动态规划 最小路径和", encoding="utf8")
        self.ctx.inputs = (path,)
        db = Library(self.root/"index.db")
        db.add("算法", [path], inputs(self.ctx))
        row, = Library(db.path).search("路径 动态", "算法")
        self.assertIn("最小", db.body(row))
        self.assertFalse(db.search("路径", "网络"))
        path.write_text("前缀和", encoding="utf8")
        db.add("算法", [path], inputs(self.ctx))
        with self.assertRaises(ValueError):
            db.remove(row)
        db.remove(db.search()[0])
        self.assertTrue(path.exists())
        self.assertFalse(db.search())

    def test_failed_import_is_atomic(self):
        db = Library(self.root/"index.db")
        with self.assertRaises(ValueError):
            db.add("测试", ["ok.txt", "bad.txt"], {"ok.txt": b"yes", "bad.txt": b"\0"})
        self.assertFalse(db.search())

    def test_coursework(self):
        body = "2026-01-01\n作业 12月18日 18:30 提交\n非法截止 2026-02-30\n交卷截止 2027/01/03"
        items = list(deadlines(body, date(2026, 12, 1)))
        self.assertEqual([d for d, _, _ in items], ["2026-12-18 18:30", "2027-01-03"])
        self.assertTrue(items[0][2])
        db = Library(self.root/"course.db")
        for due, text, _ in reversed(items):
            db.add_task("计科", due, text)
        row = db.tasks()[0]
        self.assertEqual(row[2], items[0][0])
        db.change(row)
        self.assertEqual(db.tasks()[-1][-1], 1)
        with self.assertRaises(ValueError):
            db.change(row, delete=True)
        db.change(db.tasks()[-1], delete=True)
        self.assertEqual(len(db.tasks()), 1)

    def test_record_and_minutes(self):
        device, stream = Mock(), Mock()
        stream.read.return_value = (b"\0"*6400, False)
        device.RawInputStream.return_value = nullcontext(stream)
        with patch.dict(sys.modules, {"sounddevice": device}):
            data = comm.record(2, lambda: stream.read.call_count >= 3)
        with wave.open(BytesIO(data)) as file:
            self.assertEqual(file.getnframes(), 9600)
        self.assertIn("小林负责提交", comm.digest("决定上线。小林负责提交。").split("行动项")[1])
        with patch.dict(os.environ, {"ICT_WHISPER_DIR": ""}), self.assertRaises(ValueError):
            comm.transcribe(data)

    def test_local_only_transcription(self):
        module = Mock()
        segment = Mock(start=68.1, end=70.0, text="确认版本")
        module.WhisperModel.return_value.transcribe.return_value = ([segment], None)
        for f in ("model.bin", "tokenizer.json"):
            (self.root/f).touch()
        with patch.dict(sys.modules, {"faster_whisper": module}), \
                patch.dict(os.environ, {"ICT_WHISPER_DIR": str(self.root)}), \
                patch.object(comm, "decode_recording", return_value=b"audio") as decode:
            self.assertIn("[01:08] 确认版本", comm.transcribe(b"sample"))
        decode.assert_called_once()
        self.assertTrue(module.WhisperModel.call_args.kwargs["local_files_only"])

    def test_email(self):
        message = EmailMessage()
        message["From"] = "test@example.org"
        message["Subject"] = "作业截止"
        message.set_content("请提交报告。")
        for name in ("报告.txt", "../escape.txt", "app.exe", "报告.txt"):
            message.add_attachment(b"doc", maintype="application", subtype="octet-stream", filename=name)
        mail = comm.read_mail(message.as_bytes())
        self.assertEqual(mail.group, "课程")
        self.assertEqual(len(mail.attachments), 2)
        self.assertEqual(mail.skipped, 2)
        self.assertIn("请提交", mail.preview())
        draft = comm.reply_draft(mail, mail.sender, "收到")
        result = BytesParser(policy=policy.default).parsebytes(draft)
        self.assertEqual(result["X-Unsent"], "1")
        self.assertEqual(result["To"], mail.sender)
        self.assertNotIn("请提交", result.get_content())
        with self.assertRaises(ValueError):
            comm.reply_draft(mail, "x@y.com\nCc: other@example.org", "a")

    def test_html_mail(self):
        msg = EmailMessage()
        msg.set_content("<head>bad</head><p>会议</p><script>bad</script><img src='bad'>", subtype="html")
        mail = comm.read_mail(msg.as_bytes())
        self.assertNotIn("bad", mail.body)
        self.assertEqual(mail.group, "会议")

    def test_bilingual(self):
        endpoint = Mock()
        endpoint.chat_text.return_value = json.dumps({"translation": "你好"})
        text = comm.bilingual(endpoint, "Hello. "*300, "简体中文")
        self.assertEqual(endpoint.chat_text.call_count, 2)
        self.assertEqual(text.count("Hello."), 300)
        self.assertIn("你好", text)
        endpoint.chat_text.return_value = '{"translation":false}'
        with self.assertRaises(ValueError):
            comm.bilingual(endpoint, "Hello.", "英语")

    def test_translation_consent(self):
        panel = Mock(source="example")
        with patch("src.study.panel.select_one", return_value=1), \
                patch("src.study.panel.chat_endpoint") as endpoint, \
                patch("src.study.panel.confirm", return_value=False):
            StudyPanel.translate(panel)
        panel.save.assert_not_called()
        endpoint.return_value.chat_text.assert_not_called()

    def test_batch_outputs(self):
        from PIL import Image
        buf = BytesIO()
        Image.new("RGB", (100, 90), "orange").save(buf, format="PNG")
        results = batch.convert(self.ctx, {"a.png": buf.getvalue(), "b.png": buf.getvalue()}, "webp")
        out = publish(self.ctx, results, "批量")
        paths = verified_files(out.receipt)
        self.assertEqual(len(paths), 2)
        with Image.open(paths[0]) as image:
            self.assertEqual(image.format, "WEBP")
        withdraw(out.receipt, self.root/("ICT-withdrawn-"+self.ctx.token))
        self.assertFalse(paths[0].exists())
        data = batch.convert(self.ctx, {"a.txt": b"text", "b.md": b"# heading"}, "docx")
        self.assertIn("heading", batch.convert(self.ctx, data, "txt")["b.md.docx.txt"].decode())

    @unittest.skipUnless(shutil.which("ffmpeg"), "FFmpeg required")
    def test_real_video_audio(self):
        path = self.root/"demo.mp4"
        subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "color=c=blue:s=96x96:r=10",
                        "-f", "lavfi", "-i", "sine=frequency=400", "-t", "0.4", str(path)], check=True)
        with wave.open(BytesIO(comm.decode_recording(path.read_bytes(), self.ctx.check))) as wav:
            self.assertEqual(wav.getframerate(), 16000)
        for target in ("mp4", "mp3"):
            results = batch.convert(self.ctx, {"demo.mp4": path.read_bytes()}, target)
            self.assertGreater(len(results["demo.mp4."+target]), 100)


    def test_model_draft_payload_and_cancellation(self):
        model = Mock()
        model.chat_text.return_value = '{"body":"收到，谢谢。"}'
        self.assertEqual(comm.suggest_reply(model, "资料", "感谢"), "收到，谢谢。")
        payload = json.loads(model.chat_text.call_args.args[0][1]["content"])
        self.assertEqual(payload, {"intent": "感谢", "excerpt": "资料"})
        model.chat_text.return_value = '{"body":"ok","address":"unapproved@example.org"}'
        with self.assertRaises(ValueError):
            comm.suggest_reply(model, "资料", "感谢")
        panel = Mock()
        panel.selected.return_value.body = "资料"
        with patch("src.study.panel.Form") as form, patch("src.study.panel.chat_endpoint"), \
                patch("src.study.panel.confirm", return_value=False):
            form.return_value.result = {"intent": "感谢", "excerpt": "资料"}
            StudyPanel.draft(panel)
        panel.run.assert_not_called()

    def test_startup_only_builds_controls(self):
        service = Mock()
        service.library.path = self.root/"app.db"
        with patch("src.everyday.panels.tk"), patch("src.everyday.panels.ttk"), \
                patch("src.everyday.panels.ScrolledText"), patch("src.study.panel.tk"), \
                patch("src.study.panel.ttk"), patch("src.study.panel.chat_endpoint") as endpoint, \
                patch("src.study.panel.inputs") as get_files, patch("src.study.panel.publish") as output:
            for key in TOOLS:
                with self.subTest(key=key):
                    self.assertFalse(StudyPanel(Mock(), service, key).busy)
            endpoint.assert_not_called()
            get_files.assert_not_called()
            output.assert_not_called()

    def test_panel_word_to_verified_copy(self):
        source = self.root/"course.md"
        original = b"# Test\nBody"
        source.write_bytes(original)
        service = Mock()
        service.library.path = self.root/"app.db"
        with patch("src.everyday.panels.tk"), patch("src.everyday.panels.ttk"), \
                patch("src.everyday.panels.ScrolledText"), patch("src.study.panel.tk"), \
                patch("src.study.panel.ttk"), patch("src.study.panel.confirm", return_value=True), \
                patch("src.study.panel.filedialog.askopenfilename", return_value=str(source)), \
                patch("src.study.panel.filedialog.askdirectory", return_value=str(self.root)):
            panel = StudyPanel(Mock(), service, "word")
            panel.run = lambda work, done: done(work())
            panel.style.get.return_value = "课程报告"
            panel.word()
            output, = verified_files(panel.receipts[0])
            self.assertIn("Body", office.read_text(output.name, output.read_bytes()))
            self.assertEqual(source.read_bytes(), original)
            panel.agree = lambda message: True
            panel.undo()
            self.assertFalse(output.exists())
            self.assertFalse(panel.receipts)

    def test_pdf_rejects_encrypted_files(self):
        from pypdf import PdfWriter
        buf = BytesIO()
        writer = PdfWriter()
        writer.add_blank_page(width=500, height=600)
        writer.encrypt("private")
        writer.write(buf)
        with self.assertRaises(ValueError):
            pdf.process(buf.getvalue(), "拆分")
