from datetime import datetime,timedelta
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import Mock

from src.assistant.builtin import build
from src.companion.records import Records
from src.desk.brief import course_items,overview
from src.desk.rules import Rules,ACTIONS
from src.study.library import Library


class Brief(TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.path = self.root/"agenda.db"
        self.rules = Rules(self.path)

    def test_quiet(self):
        self.assertFalse(self.rules.muted(0))
        for start,stop in [(23*60,6*60),(12*60,14*60)]:
            self.rules.set_quiet(start,stop)
            other = Rules(self.path)
            self.assertTrue(other.muted(start))
            self.assertTrue(other.muted(stop-1))
            self.assertFalse(other.muted(stop))
            self.assertFalse(other.muted(start-1))
        with self.assertRaises(ValueError):
            self.rules.set_quiet(1440,12)

    def test_snooze(self):
        self.rules.add("time","","检查",ACTIONS[0],60,confirmed=True)
        self.rules.tick(100)
        row, = self.rules.alerts(100)
        self.rules.snooze(row,10,100)
        with self.assertRaises(ValueError):
            self.rules.accept(row["id"],row["stamp"])
        other = Rules(self.path)
        self.assertFalse(other.alerts(699))
        updated, = other.alerts(700)
        self.assertEqual(updated["stamp"],700)
        other.accept(updated["id"],700)
        self.assertFalse(other.alerts(700))

    def test_day(self):
        rows = [(1,"算法","2026-12-14","复习",0),(2,"系统","2026-12-14","完成",1)]
        items = list(course_items(rows,datetime(2026,12,14,12)))
        self.assertEqual([s.priority for s in items],[1])
        self.assertEqual(next(course_items(rows,datetime(2026,12,15))).priority,0)

    def test_overview(self):
        db = Records(self.root/"r.db")
        lib = Library(self.root/"lib.db")
        db.add("project","local","测试",{},confirmed=True)
        db.add("milestone","workspace-1","标记",{"next":"查资料"},confirmed=True)
        now = datetime.now()+timedelta(days=5)
        lib.add_task("数学",(now-timedelta(days=1)).date().isoformat(),"复习")
        j = Mock()
        j.recent.return_value = [(str(i),now.isoformat(),"paused","步骤") for i in range(2)]
        j.load.return_value = {"results":[dict(tool="health",status="failed")]*2,"decisions":3}
        report,items = overview(j,self.rules,db,lib,build(),now)
        self.assertEqual(items[0].panel,"courses")
        self.assertIn("6 次",report)
        self.assertTrue(any(s.panel=="projects" for s in items))
        self.assertTrue(any("2 个任务" in s.label for s in items))
        self.assertEqual(sum(s.panel=="task" for s in items),2)
