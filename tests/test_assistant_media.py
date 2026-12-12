from pathlib import Path
import shutil
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import Mock
from uuid import uuid4
import wave

from src.assistant.builtin import build
from src.assistant.catalog import Context
from src.assistant.outputs import verified_files
from src.assistant.tasks import Session, Journal, step
from src.assistant.transfer import packed


class MediaTests(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.catalog = build()

    def convert(self, tool, paths, **args):
        ctx = Context(self.root, inputs=paths, destination=self.root, token=uuid4().hex)
        output = self.catalog.execute(tool,args,ctx)
        self.assertEqual(output.status,"ok",output.local)
        return verified_files(output.receipt)

    def test_extract_office(self):
        from openpyxl import Workbook
        path = self.root/"sample.xlsx"
        book = Workbook()
        book.active.append(["成绩",88])
        book.save(path)
        files = [path]
        for name, tag in [("a.docx","word/document.xml"),("a.pptx","ppt/slides/slide1.xml")]:
            path = self.root/name
            path.write_bytes(packed({tag:"<p>成绩 88</p>".encode()}))
            files.append(path)
        result = self.convert("documents",files, action="text")
        self.assertEqual(len(result),3)
        for item in result:
            self.assertIn("成绩",item.read_text(encoding="utf8"))

    def test_merge_pdf(self):
        from pypdf import PdfWriter, PdfReader
        paths = []
        for size in (80,110):
            writer = PdfWriter()
            writer.add_blank_page(width=size,height=100)
            path = self.root/f"{size}.pdf"
            writer.write(path)
            paths.append(path)
        result, = self.convert("documents",paths,action="merge_pdf")
        sizes = [p.mediabox.width for p in PdfReader(result).pages]
        self.assertEqual(sizes,[80,110])

    def test_convert_then_pack(self):
        from PIL import Image
        from zipfile import ZipFile
        s = Session.create(Journal(self.root/"task.sqlite3"),self.catalog,"缩小并打包")
        img = self.root/"sample.png"
        Image.new("RGBA",(600,300),"blue").save(img)
        s.plan([step("images",{"quality":80,"edge":240,"format":"jpeg"})])
        s.perform(Context(self.root,inputs=[img],destination=self.root))
        s.plan([step("archives",{"action":"pack"},source=1)])
        s.perform(Context(self.root,destination=self.root))
        image, zipfile = [verified_files(row["receipt"])[0] for row in s.s["results"]]
        with Image.open(image) as out:
            self.assertEqual(out.size,(240,120))
        with ZipFile(zipfile) as zip:
            self.assertEqual(zip.read(image.name),image.read_bytes())

    @unittest.skipUnless(shutil.which("ffmpeg"), "FFmpeg unavailable")
    def test_real_audio_conversion(self):
        source = self.root/"test.wav"
        with wave.open(str(source),"wb") as f:
            f.setparams((1,2,16000,0,"NONE","NONE"))
            f.writeframes(b"\0"*32000)
        result, = self.convert("media",[source],action="audio")
        self.assertGreater(result.stat().st_size,100)

    @unittest.skipUnless(shutil.which("tesseract"), "Tesseract unavailable")
    def test_real_ocr(self):
        from PIL import Image, ImageDraw, ImageFont
        source = self.root/"test.png"
        img = Image.new("RGB",(550,140),"white")
        ImageDraw.Draw(img).text((25,25),"HELLO 123",fill="black",font=ImageFont.load_default(size=64))
        img.save(source)
        output = self.catalog.execute("ocr",{"language":"eng"},Context(self.root, inputs=[source]))
        self.assertIn("HELLO",output.local)
        self.assertNotIn("HELLO",output.fact)

    def test_vision_requires_preview(self):
        ctx = Context(self.root,vision=Mock(return_value="sensitive description"))
        with self.assertRaises(ValueError):
            self.catalog.execute("vision",{},ctx)
        ctx.vision.assert_not_called()
        ctx.preview = b"authorized bytes"
        result = self.catalog.execute("vision",{},ctx)
        self.assertNotIn("sensitive", result.fact)
        self.assertEqual(ctx.vision.call_args.args[-1],ctx.preview)
