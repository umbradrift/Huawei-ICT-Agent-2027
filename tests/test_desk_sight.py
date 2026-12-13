from PIL import Image,ImageDraw,ImageFont
from unittest import TestCase,skipUnless
import shutil
import subprocess

from src.desk.sight import compare,decode,region,png
from src.assistant.documents import picture


class SightTests(TestCase):
    def test_region(self):
        self.assertEqual(region((10,10),(10,10),(200,200)),(0,0,100,65))
        self.assertEqual(region((120,110),(3,4),(100,100)),(3,4,100,100))
        with self.assertRaises(ValueError):
            region((300,300),(301,300),(100,100))

    def test_delta(self):
        a = Image.new("RGB",(100,100))
        b = a.copy()
        ImageDraw.Draw(b).rectangle((10,10,19,19),fill="white")
        self.assertEqual(compare(a,picture(png(b))),((10,10,20,20),.01))
        with self.assertRaises(ValueError):
            compare(a,b.crop((0,0,10,10)))

    def test_untrusted(self):
        size = (800,400)
        self.assertEqual(decode('{"answer":"ok","box":[500,0,750,500]}',size)[1],(400,0,600,200))
        self.assertIsNone(decode('{"answer":"x","box":[0,0,1,1200]}',size)[1])
        self.assertIsNone(decode("click",size)[1])

    @skipUnless(shutil.which("tesseract"),"Install tesseract")
    def test_local_ocr(self):
        scene = Image.new("RGB",(620,130),"white")
        try:
            font = ImageFont.truetype("DejaVuSans.ttf",60)
        except OSError:
            font = ImageFont.load_default(size=60)
        ImageDraw.Draw(scene).text((25,10),"WINDOW HELP",font=font,fill="black")
        result = subprocess.run(["tesseract","stdin","stdout","-l","eng"],input=png(scene),
                                check=True,capture_output=True,timeout=30)
        self.assertIn(b"WINDOW",result.stdout)
