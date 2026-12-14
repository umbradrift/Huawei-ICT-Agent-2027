from pathlib import Path
import json
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch,Mock
from zipfile import ZipFile

from scripts import install_desktop as installer,package_planner
from src.assistant.builtin import build
from src.assistant.tasks import Session,step,Journal
from src.assistant.runtime import Runtime
from src.desk import control
from src.desk.dashboard import Admin,Dashboard
from src.desktop_forms import chat_endpoint
from src.screenshot_assistant import Endpoint,OVERRIDES


class Console(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.catalog = build()

    def test_flow_metrics(self):
        db = Journal(self.root/"tasks.db")
        s = Session.create(db,self.catalog,"资料")
        s.plan([step("backup"),step("restore",source=1)])
        self.assertEqual(control.flow(s.s,self.catalog)[1][2],"引用 #1")
        s.reject()
        self.assertIn("0/1",control.metrics(db))
        self.assertIn("result",control.trace(db.path,s.s["id"]))

    def test_extensions(self):
        spec = json.loads((installer.ROOT/"docs/health-check.json").read_text(encoding="utf8"))
        self.assertEqual(len(control.validate_extension(spec,self.catalog)),3)
        for bad in [dict(tool="unknown",args={},source=0),dict(tool="find",args={"keyword":"private"},source=0),
                    dict(tool="settings",args={},source=4),dict(tool="hardware",args={},source=0,code="no")]:
            with self.assertRaises(ValueError):
                control.validate_extension(dict(spec,steps=[bad]),self.catalog)

    def test_runtime(self):
        rt = Mock()
        rt.invoke.return_value = {"action":"ask","question":"是否继续？"}
        self.assertIn("未执行",control.probe(rt,self.catalog))
        rt.invoke.return_value = {"action":"execute"}
        with self.assertRaises(ValueError):
            control.probe(rt,self.catalog)
        with self.assertRaises(ValueError):
            Runtime.checked("http://example.org/runtimes/demo/invocations","secret")

    def test_local(self):
        model = Endpoint.checked("http://127.0.0.1:9000/v1","local","")
        with patch.dict(OVERRIDES,ICT_CHAT=model):
            self.assertIs(chat_endpoint(),model)
        with self.assertRaises(ValueError):
            Endpoint.checked("http://example.org","test","key")

    def test_package(self):
        target = self.root/"cloud.zip"
        package_planner.package(target)
        with ZipFile(target) as z:
            self.assertEqual({k for k in z.namelist() if k.startswith("src/")},{
                "src/model_endpoint.py","src/assistant/__init__.py","src/assistant/runtime.py",
                "src/assistant/protocol.py","src/assistant/meter.py"})
            z.extractall(self.root)
        subprocess.run([sys.executable,"-c","from src.assistant.runtime import decide"],cwd=self.root,check=True)
        with self.assertRaises(FileExistsError):
            package_planner.package(target)

    def test_installer(self):
        release = self.root/("v"+"a"*32)
        release.mkdir()
        installer.copy_sources(installer.ROOT,release)
        self.assertTrue((release/"src/mods/r2rules.json").is_file())
        self.assertFalse((release/".env").exists())
        installer.switch(self.root,release.name)
        previous = (self.root/"Launch.cmd").read_text()
        with self.assertRaises(ValueError):
            installer.switch(self.root,"bad")
        self.assertEqual((self.root/"Launch.cmd").read_text(),previous)
        subprocess.run([sys.executable,"-c","import src.game_capture_app; from src.assistant.builtin import build; build()"],
                       cwd=release,check=True)

    def test_runtime_check_approval(self):
        admin, endpoint = Mock(), Mock()
        endpoint.base = "https://example.invalid/runtimes/demo/invocations"
        with patch.object(Runtime,"configured",return_value=endpoint), \
             patch("src.desk.dashboard.confirm",side_effect=[False,True]):
            Admin.runtime_check(admin)
            admin.run.assert_not_called()
            Admin.runtime_check(admin)
            admin.run.assert_called_once_with(endpoint.probe,admin.show)

    def test_dashboard(self):
        host = Mock()
        host.library.path = self.root/"gallery.db"
        with patch("src.desk.dashboard.tk"),patch("src.desk.dashboard.ttk") as ttk:
            ttk.Combobox.return_value.current.return_value = 0
            ttk.Entry.return_value.get.return_value = ""
            ttk.Treeview.return_value.selection.return_value = ()
            page = Dashboard(Mock(),host)
            self.assertEqual(len(page.keys),len(self.catalog.tools))
            host.open_task_panel.assert_not_called()
