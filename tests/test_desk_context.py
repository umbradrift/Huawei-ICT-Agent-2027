import unittest
from datetime import datetime
from pathlib import Path
from tempfile import TemporaryDirectory
import os

from src.companion.records import Records
from src.desk.context import edges,notes,search,activity,SOURCES
from src.assistant.tasks import Journal,Session,step
from src.assistant.catalog import Output
from src.assistant.builtin import build
from src.desk.planning import propose


class Context(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.db = Records(self.root/"companion.sqlite3")
        self.tasks = Journal(self.root/"task.db")

    def test_dates(self):
        for name in ("实验报告.docx","demo.msi","报告.pdf"):
            p = self.root/name
            p.write_text("test")
            at = datetime(2026,12,12,13).timestamp()
            os.utime(p,(at,at))
        for q,number in [("昨天写的实验报告",1),("今天的文档",0),("我刚才下载的安装包在哪",1)]:
            self.assertEqual(search(self.root,q,lambda:None,datetime(2026,12,13))[1],number)
        task = Session.create(self.tasks,build(),"我刚才下载的安装包在哪")
        self.assertEqual(propose(task)[0]["tool"],"project_search")

    def test_notes(self):
        for label,expiry in [(0,0),(1,1),(2,0)]:
            self.db.add("project_note","a","报告",dict(source=SOURCES[label],until=expiry,tags=["课程"]),confirmed=True)
        self.assertEqual(len(list(notes(self.db,"a",history=True))),3)
        self.assertEqual(edges(self.db,"a")[("课程","报告")],1)
        self.assertEqual(list(notes(self.db,"b")),[])

    def test_activity(self):
        task = Session.create(self.tasks,build(),"查硬件")
        task.plan([step("hardware")])
        task.record(Output("完成"))
        self.assertEqual(len(activity(self.tasks, "hardware")),1)
        self.assertFalse(activity(self.tasks,allowed=set()))

    def test_project_lifecycle(self):
        from src.desk.projects import drop,rank,scope
        self.assertEqual(rank([("计算机",[]),("华为比赛",["ICT"])],"继续ICT项目"),[(3,1)])
        key = self.db.add("project","local","比赛",{},confirmed=True)
        self.db.add("binding",scope(key),"task",{},confirmed=True)
        self.db.add("project_note","个人","不相关",{},confirmed=True)
        self.db.add("checkpoint","local","现场",{},confirmed=True)
        drop(self.db,key)
        self.assertFalse(self.db.rows("binding",scope(key)))
        self.assertTrue(self.db.rows("checkpoint","local"))
        self.assertTrue(self.db.rows("project_note","个人"))
