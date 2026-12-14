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

    def test_inflight(self):
        from src.memory_workflow import run_turn
        k = self.add("手机","手机的颜色")
        calls = []
        def model(stage,*args):
            calls.append(stage)
            if stage=="query":
                return dict(query="手机")
            invalidate(self.path,[k])
            return dict(action="expand",memory_id="1")
        with self.assertRaisesRegex(ValueError,"记忆已变化"):
            run_turn([],self.store,model)
        self.assertEqual(calls,["query","select"])

    def test_decoded_reuse_and_invalidation(self):
        key = self.add("历史样本","本地文件报告")
        idx = Index(self.path)
        self.assertEqual(idx.search("报告")[0]["id"],key)
        misses = idx.decode.cache_info().misses
        self.assertGreater(misses,0)
        self.assertEqual(idx.search("文件")[0]["id"],key)
        self.assertEqual(idx.decode.cache_info().misses,misses)
        self.assertGreater(idx.decode.cache_info().hits,0)
        invalidate(self.path,[key])
        self.assertFalse(idx.search("报告"))
        self.assertEqual(idx.decode.cache_info().currsize,0)

    def test_sparse_matches_dense(self):
        import json
        from math import fsum
        from src.assistant.recall import decode_vector,dot
        from src.memory_history import offline_embed
        from src.memory_workflow import unit_vector
        v = unit_vector(offline_embed("周报 记录04"))
        u = unit_vector(offline_embed("周报 记录05"))
        self.assertEqual(dot([(i,x) for i,x in enumerate(v) if x],decode_vector(json.dumps(u))),
                         fsum(a*b for a,b in zip(v,u)))
        for bad in ("[]","not-json",json.dumps([float("nan")]*512)):
            self.assertIsNone(decode_vector(bad))

    def test_pages(self):
        for i in range(25):
            self.add(f"同名材料第{i}次",f"报告{i}")
        idx = Index(self.path)
        from unittest.mock import Mock
        idx.embed = Mock(wraps=idx.embed)
        seen = {r["id"] for r in idx.search("同名材料")}
        self.assertEqual(len(seen),10)
        self.assertFalse(seen.intersection(r["id"] for r in idx.search("同名材料",seen=seen)))
        idx.embed.assert_called_once()
        invalidate(self.path,list(seen))
        self.assertFalse(seen.intersection(r["id"] for r in idx.search("同名材料")))
        self.assertEqual(idx.search("天气"),[])

    def test_near_duplicate(self):
        self.add("记录1","项目=华为 这是一份需要明天继续提交的材料1")
        self.add("记录2","项目=华为 这是一份需要明天继续提交的材料2")
        self.assertEqual(similar(self.path)[0][0],"内容接近")

    def test_explicit_entities(self):
        self.add("通用资料","项目=华为 这份数据分析报告整理完毕")
        best = self.add("竞赛记录","项目=华为云 上传前还需核对分析报告")
        exact = self.add("另一个项目","项目=课程 华为云的数据分析报告整理完毕")
        index = Index(self.path)
        self.assertEqual(index.search("华为云的数据分析报告整理")[0]["id"],exact)
        rows = index.search("华为云项目的数据分析报告整理")
        self.assertEqual(rows[0]["id"],best)
        self.assertIn("项目=华为云",rows[0]["reason"])

    def test_scoped_query_and_follow(self):
        a = self.add("甲","项目=星海 设备=电脑1 报告")
        b = self.add("乙","项目=星海 设备=电脑12 另一份报告")
        self.add("丙","项目=星海云 设备=电脑1 报告")
        idx = Index(self.path)
        self.assertEqual([r["id"] for r in idx.search("项目=星海 设备=电脑1 报告")],[a])
        self.assertEqual([r["id"] for r in idx.search("项目=星海",anchor=a)],[b])
        self.assertEqual(idx.search("项目=星海云",anchor=a),[])
        self.assertFalse(idx.search("项目=不存在 报告"))
        self.assertEqual({a,b},{r["id"] for r in idx.search("项目=星海")})

    def test_numeric_prefix(self):
        from src.assistant.recall import explicit_tags
        self.add("样本甲","设备=电脑1")
        self.add("样本乙","设备=电脑12")
        self.assertEqual(explicit_tags("电脑12和电脑1",Index(self.path).rows),{"设备=电脑1","设备=电脑12"})
        self.assertEqual(explicit_tags("电脑123",Index(self.path).rows),set())
        self.assertEqual(explicit_tags("电脑12的日志",Index(self.path).rows),{"设备=电脑12"})
