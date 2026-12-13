"""Deterministic synthetic retrieval checks. No service or user dataset required."""
from pathlib import Path
from tempfile import TemporaryDirectory
from time import perf_counter
from statistics import median
from src.memory_history import local_store, store_version
from src.assistant.recall import Index


def benchmark(n=360):
    with TemporaryDirectory() as tmp:
        path = Path(tmp)/"sample.db"
        store = local_store(path)
        queries = []
        for i in range(n):
            name = ("实验报告","会议纪要","游戏配置","课程设计","项目材料")[i%5]
            code = f"凭据编号X{(i*137+23)%10007:04d}"
            key = store_version(store,"event",f"主题{i%18}",f"{name} · 第{i+1}次",
                f"项目=小组{i%12} 设备=电脑{i%9} 核对{name}时记录了{code}。已保存工作记录，下一步核对修订内容与交付版本。")
            if i%9 == 0:
                queries.append((name+code,key))
        idx = Index(path)
        timings, hits = [], 0
        for query, key in queries:
            start = perf_counter()
            rows = idx.search(query, limit=3)
            timings.append((perf_counter()-start)*1000)
            hits += key in {r["id"] for r in rows}
        return {"records":n,"queries":len(queries),"top3_hits":hits,"median_ms":round(median(timings),1)}


if __name__ == "__main__":
    print(benchmark())
