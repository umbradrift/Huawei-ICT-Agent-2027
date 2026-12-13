import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from src.desk.awareness import Observation, formats, visible, directory


class AwarenessTests(unittest.TestCase):
    def test_scope(self):
        calls = []
        def desktop(apps,exclude):
            calls.append(apps)
            return [("code.exe", True,(0,0,100,100))]
        o = Observation()
        with self.assertRaises(ValueError):
            o.sample(["code.exe"],"",[],[],inspect=desktop)
        self.assertFalse(calls)
        o.paused = False
        self.assertIn("开发",o.sample(["Code.exe"],"",[],[],inspect=desktop))
        self.assertEqual(calls,[{"code.exe"}])
        with self.assertRaises(ValueError):
            o.sample(["*.exe"],"",[],[],inspect=desktop)
        o.clear()
        self.assertFalse(o.modes)
        self.assertTrue(o.paused)

    def test_project_and_delta(self):
        o = Observation(False)
        with TemporaryDirectory() as root:
            p = Path(root)
            for name in ["华为.docx","账号密码.txt","private.log","test.key","秘密","忽略.log",".env"]:
                (p/name).write_text("x")
            (p/"dir").mkdir()
            (p/"dir"/"deep").touch()
            self.assertEqual(set(directory(root,["秘密","忽略"])),{"华为.docx"})
            def sample(exclude=("秘密","忽略")):
                return o.sample([],root,exclude,[("比赛",["华为"])])
            self.assertIn("比赛",sample())
            (p/"华为.docx").write_text("new")
            (p/"note.txt").touch()
            result = sample()
            self.assertIn("变化 1",result)
            self.assertIn("新增 1",result)
            (p/"note.txt").unlink()
            self.assertIn("移出 1",sample())
            self.assertIn("基线",sample(["华为"]))
            o.clear()
            self.assertIsNone(o.previous)

    def test_filter(self):
        for name in ["登录.xlsx","1Password.exe","payment_token","a\nb","验证码","隐私浏览"]:
            self.assertFalse(visible(name,()))
        self.assertEqual(formats({13,15}.__contains__),"文件、文本")
