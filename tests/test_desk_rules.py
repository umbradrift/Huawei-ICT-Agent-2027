from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from src.desk.proactive import candidates, topic_links
from src.desk.rules import Rules,ACTIONS


class Schedule(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.path = self.root/"rules.db"
        self.rules = Rules(self.path)

    def test_restarts(self):
        for n in [0,60]:
            self.rules.add("time","","提醒",ACTIONS[1],100,n,confirmed=True)
        self.rules.tick(450)
        copy = Rules(self.path)
        copy.tick(450)
        self.assertEqual(len(copy.alerts()),2)
        copy.tick(460)
        self.assertEqual(len(copy.alerts()),3)
        copy.accept(1)
        self.assertEqual(len(copy.alerts()),2)

    def test_folder_and_revoke(self):
        folder = self.root/"folder"
        folder.mkdir()
        self.rules.add("folder",str(folder),"整理",ACTIONS[0],1,confirmed=True)
        (folder/"hello").touch()
        self.rules.tick()
        self.rules.tick()
        self.assertEqual(len(self.rules.alerts()),1)
        self.rules.change(self.rules.rows()[0],True)
        self.assertEqual(self.rules.alerts(),[])

    def test_folder_coalescing(self):
        folder = self.root/"inbox"
        folder.mkdir()
        self.rules.add("folder",str(folder),"补件",ACTIONS[0],1,confirmed=True)
        for i in range(3):
            (folder/str(i)).touch()
            self.rules.tick(100+i)
        alert, = self.rules.alerts(105)
        self.rules.snooze(alert,1,now=105)
        (folder/"another").touch()
        self.rules.tick(110)
        self.assertFalse(self.rules.alerts(111))
        self.assertEqual(len(self.rules.alerts(165)),1)

    def test_edges(self):
        with patch("src.desk.rules.observe",side_effect=["0","1","1","0","1"]):
            self.rules.add("start","a.exe","已启动",ACTIONS[0],1,confirmed=True)
            for _ in range(4):
                self.rules.tick()
        self.assertEqual(len(self.rules.alerts()),2)
        with self.assertRaises(ValueError):
            self.rules.add("time","","hi",ACTIONS[0],10)

    def test_memory(self):
        s = dict(goal="看看资料。以后按日期分类",notes=[],hints=["key"])
        self.assertEqual(list(candidates(s)),["以后按日期分类"])
        self.assertEqual(topic_links(s,[dict(id="key")]),[dict(id="key")])
