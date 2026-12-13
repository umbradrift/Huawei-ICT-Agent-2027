import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from src.memory_history import local_store, store_version, invalidate
from src.assistant.recall import Index, similar


class Recall(unittest.TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name)/"db"
        self.store = local_store(self.path)

    def add(self, title, text):
        return store_version(self.store,"event","",title,text)

    def test_traversal_and_expiry(self):
        a = self.add("起点","项目=竞赛 目标=报送")
        b = self.add("进展","项目=竞赛 设备=笔记本")
        c = self.add("电脑","设备=笔记本 文件=总结")
        rows = Index(self.path).search("",anchor=a)
        self.assertEqual([(r["id"],r["hops"]) for r in rows],[(b,1),(c,2)])
        invalidate(self.path,[b])
        self.assertFalse(Index(self.path).search("",anchor=a))

    def test_pages(self):
        for i in range(25):
            self.add(f"同名材料第{i}次",f"报告{i}")
        idx = Index(self.path)
        seen = {r["id"] for r in idx.search("同名材料")}
        self.assertEqual(len(seen),10)
        self.assertFalse(seen.intersection(r["id"] for r in idx.search("同名材料",seen=seen)))
        self.assertEqual(idx.search("天气"),[])

    def test_near_duplicate(self):
        self.add("记录1","项目=华为 这是一份需要明天继续提交的材料1")
        self.add("记录2","项目=华为 这是一份需要明天继续提交的材料2")
        self.assertEqual(similar(self.path)[0][0],"内容接近")
