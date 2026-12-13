from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import Mock

from scripts import install_desktop
from scripts.check_workbench import benchmark
from src.desk.control import estimate
from src.desk.selfcheck import check


class Readiness(TestCase):
    def test_estimate(self):
        j = Mock()
        j.recent.return_value = [("id",None,None,None)]
        j.load.return_value = dict(decisions=4,planner_trace=[
            dict(provider="agentarts/system",call=1),dict(provider="direct",call=2),
            dict(provider="direct",call=2),dict(provider="unknown",call=3)])
        result = estimate(j,"0.12","0.025")
        self.assertIn("¥0.145000",result)
        self.assertIn("2 次缺少",result)
        for value in ["NaN","-1","inf","1e10",""]:
            with self.assertRaises(ValueError):
                estimate(j,value,"0")

    def test_version_change(self):
        with TemporaryDirectory() as tmp:
            home = Path(tmp)
            release = home/("v"+"d"*32)
            release.mkdir()
            install_desktop.copy_sources(install_desktop.ROOT,release)
            self.assertGreater(install_desktop.verify(home,release.name),0)
            with self.assertRaises(ValueError):
                install_desktop.verify(home,"../other")
            (release/"src/desk/selfcheck.py").write_bytes(b"changed")
            with self.assertRaises(ValueError):
                install_desktop.switch(home,release.name)
            self.assertFalse((home/"Launch.cmd").exists())

    def test_installed_fixture(self):
        self.assertEqual(check()["fixture"],"passed")

    def test_chinese_routes(self):
        n,issues = benchmark()
        self.assertGreaterEqual(n,100)
        self.assertEqual(issues,[])
