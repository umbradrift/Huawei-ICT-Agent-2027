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


def descriptive():
    """Same subjects recur across projects. The query omits the title and any record ID."""
    projects = "星海 青松 白鹭 南山 远航 琥珀 翠竹 云雀 萤火 青石 秋水 晨光".split()
    subjects = [("文件整理","整理资料"),("游戏配置","游戏设置"),("课堂笔记","上课的笔记"),
                ("性能分析","性能排查"),("会议纪要","开会记录"),("项目答辩","答辩材料")]
    actions = [("归档","存档"),("核对","核对一下"),("导出","导出的版本"),
               ("恢复","找回"),("备份","备份过的")]
    with TemporaryDirectory() as temp:
        path = Path(temp)/"descriptive.db"
        store = local_store(path)
        cases = []
        for i,project in enumerate(projects):
            for j,(topic,phrase) in enumerate(subjects):
                for k,(action,verb) in enumerate(actions):
                    key = store_version(store,"event",topic,f"{project} · {topic} · {action}记录",
                        f"项目={project} 设备=电脑{(i+j)%4} 上次处理{topic}时已经做了{action}，记录在小组工作台，之后还要确认进度。")
                    if (i+j+k)%6==0:
                        cases.append((f"我在{project}那边{verb}的{phrase}在哪",key))
        idx = Index(path)
        counts = {1:0,3:0,10:0}
        times = []
        for text,key in cases:
            start = perf_counter()
            rows = idx.search(text,limit=10)
            times.append((perf_counter()-start)*1000)
            for n in counts:
                counts[n] += any(r["id"]==key for r in rows[:n])
        return dict(records=len(idx.rows),queries=len(cases),hits=counts,median_ms=round(median(times),1))


if __name__ == "__main__":
    print("with identifiers",benchmark())
    print("descriptive",descriptive())
