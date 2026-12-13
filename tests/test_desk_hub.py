import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock,patch
from src.assistant.catalog import Context
from src.desk import bridge
from src.desk.hub import Hub
from src.everyday.downloads import archive_name
from src.study.library import Library


class HubTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)

    def test_index_and_versions(self):
        library = Library(self.root/"s.db")
        files = []
        for name in ("earlier","later"):
            folder = self.root/name
            folder.mkdir()
            path = folder/"course.txt"
            path.write_text("课程 "+name,encoding="utf8")
            files.append(path)
        bridge.index(library,[p.parent for p in files],"",lambda:None)
        self.assertEqual(len(library.search("课程")),2)
        text = bridge.versions(Context(self.root,inputs=files))
        self.assertIn("earlier",text)
        self.assertIn("later",text)

    def test_public(self):
        with patch("src.desk.bridge.launch_browser") as start:
            tab = start.return_value.__enter__.return_value
            tab.snapshot.return_value = dict(url="https://example.org/",title="a",text="hello",
                controls=[dict(label="姓名",actions=["fill"]),dict(label="密码",actions=["fill"])])
            page, = bridge.pages(["https://example.org/"],lambda:None)
            self.assertEqual(bridge.fill(page["fields"],{"姓名":"示例","密码":"private"}),"姓名  示例")
            tab.fill.assert_not_called()
        self.assertTrue(archive_name("https://example.org/path/a.pdf","a"*64).startswith("文档/"))

    def test_calendar(self):
        data = bridge.ical([bridge.event("实验课"*30,"2027-01-01 09:15",45,"学校")])
        self.assertIn(b"DTEND:20270101T100000",data)
        self.assertTrue(all(len(r)<=75 for r in data.splitlines()))
        with self.assertRaises(ValueError):
            bridge.event("hello\nEND:VEVENT","2027-01-01 11:00",10,"A")

    def test_mobile(self):
        card = dict(id="a"*32,goal="整理",version="ICT1")
        self.assertEqual(bridge.card(json.dumps(card)),card)
        with self.assertRaises(ValueError):
            bridge.card(json.dumps(dict(card,action="run")))
        self.assertNotIn("innerHTML",bridge.PHONE)

    def test_hubs(self):
        host = Mock()
        host.screenshot_panel.library.path = self.root/"gallery.db"
        with patch("src.everyday.panels.tk"),patch("src.everyday.panels.ttk"), \
                patch("src.everyday.panels.ScrolledText"),patch("src.companion.base.ttk"):
            for k in ["checkpoint","portable","calendar","webdesk","archive_desk"]:
                self.assertFalse(Hub(Mock(),host,k,"").busy)
