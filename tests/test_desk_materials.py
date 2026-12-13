from io import BytesIO
from zipfile import ZipFile
import shutil
import unittest
from PIL import Image,ImageDraw
from pypdf import PdfReader
from src.desk import materials as m


def page():
    p = Image.new("RGB",(900,500),"white")
    ImageDraw.Draw(p).text((60,60),"Course Report 2026",fill="black",font_size=48)
    buf = BytesIO()
    p.save(buf,"PNG")
    return buf.getvalue()


class Materials(unittest.TestCase):
    def test_submit(self):
        files = {"report.pdf":b"PDF","main.py":b"code","1.png":page()}
        need,size = m.requirements("请提交报告、源代码、截图，20MB内")
        self.assertEqual(need,"报告 源码 截图")
        with ZipFile(BytesIO(m.pack(files,need,"001",size)["001.zip"])) as z:
            self.assertEqual(set(z.namelist()),set(files))
        for requirements,title,mb in [("表格","ok","20"),(need,"../a","20"),(need,"ok",".00001")]:
            with self.assertRaises(ValueError):
                m.pack(files,requirements,title,mb)

    def test_text(self):
        self.assertEqual(m.tidy([" foo\nfoo","x"]),"foo\nx")
        self.assertEqual(m.tidy(["a  =1"],True),"a\t'=1")
        _,f = m.diagnose("a.txt","报告".encode("gb18030"),"gb18030")
        self.assertEqual(list(f.values())[0].decode(),"报告")
        self.assertIn(".png",m.diagnose("a.doc",page())[0])
        self.assertIn("001-report.txt",m.rename({"a.txt":b"report"},"{序号}-{标题}","2026"))
        with self.assertRaises(ValueError):
            m.rename({"a.txt":b"1","b.txt":b"2"},"same","2026")

    def test_image(self):
        data = page()
        self.assertLessEqual(len(m.jpeg(data,6)["compressed.jpg"]),6144)
        self.assertIn("近似",m.photo_report({"a":data,"b":data},lambda:None))

    @unittest.skipUnless(shutil.which("tesseract"),"local OCR optional")
    def test_pdf(self):
        data = m.enhance(page(),0,"eng",lambda:None)["searchable.pdf"]
        self.assertIn("2026",PdfReader(BytesIO(data)).pages[0].extract_text())
        self.assertIn("双面 1 张",m.printing(data,"1"))
