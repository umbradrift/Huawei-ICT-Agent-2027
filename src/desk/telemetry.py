"""Local measurements and bounded, non-executing imports."""
from collections import defaultdict
from csv import DictReader
from datetime import datetime
from io import StringIO
from math import isfinite
from pathlib import Path
from statistics import mean,median
import json
import re
import shutil
import time


def sample(seconds,check):
    import psutil
    if not 2<=seconds<=180:
        raise ValueError("每轮 2–180 秒。")
    def counters():
        disk = psutil.disk_io_counters()
        net = psutil.net_io_counters()
        return {"disk":(disk.read_bytes+disk.write_bytes) if disk else None,
                "net":(net.bytes_sent+net.bytes_recv) if net else None}
    def apps():
        result = {}
        for p in psutil.process_iter(["pid","name","create_time","cpu_times","memory_info"]):
            check()
            f = p.info
            if f["pid"] and all(f.get(k) for k in ("name","create_time","cpu_times","memory_info")):
                cpu = f["cpu_times"]
                result[(f["pid"],f["create_time"])] = (f["name"][:80],cpu.user+cpu.system,f["memory_info"].rss)
        return result
    previous,base = counters(),apps()
    before = start = time.monotonic()
    series = []
    for _ in range(seconds):
        check()
        cpu = psutil.cpu_percent(interval=1,percpu=True)
        current,active = counters(),apps()
        now = time.monotonic()
        dt = now-before
        rates = {k:round((v-previous[k])/dt/2**20,2) if v is not None and previous[k] is not None
                 and v>=previous[k] else None for k,v in current.items()}
        by_app = defaultdict(lambda:[0,0])
        for identity,(name,used,rss) in active.items():
            if identity in base:
                by_app[name][0] += max(0,used-base[identity][1])*100/dt/max(len(cpu),1)
            by_app[name][1] += rss/2**20
        top = set(sorted(by_app,key=lambda n:by_app[n][0],reverse=True)[:5])
        top.update(sorted(by_app,key=lambda n:by_app[n][1],reverse=True)[:5])
        series.append(dict(second=round(now-start,3),cpu=round(mean(cpu),1),core=max(cpu),
                           ram=psutil.virtual_memory().percent,**rates,
                           apps={n:list(map(lambda v:round(v,2),by_app[n])) for n in sorted(top)}))
        previous,base,before = current,active,now
    return series


def describe(rows):
    if not rows:
        raise ValueError("请先采样或加载记录。")
    lines = [f"采样 {len(rows)} 次 · {rows[-1]['second']:.1f} 秒"]
    for key,label in [("cpu","CPU %"),("core","最忙核心 %"),("ram","内存 %"),
                      ("disk","磁盘读写 MiB/s"),("net","网络收发 MiB/s")]:
        values = [r[key] for r in rows if r.get(key) is not None]
        lines.append(label+(" · 均值 %.2f · 峰值 %.2f"%(mean(values),max(values)) if values else " · 缺少数据"))
    lines.append("进程按名称合并，统计入榜样本，常驻内存可能含共享页。")
    seen = defaultdict(list)
    for row in rows:
        for key,value in row["apps"].items():
            seen[key].append(value)
    for key,values in sorted(seen.items(),key=lambda item:-sum(v[0] for v in item[1]))[:15]:
        lines.append(f"{key} · 入榜 {len(values)} 次 · CPU 峰值 {max(v[0] for v in values):.1f}% · "
                     f"内存首末 {values[0][1]:.0f} → {values[-1][1]:.0f} MiB")
    return "\n".join(lines)


def correlate(data,series,offset,fps):
    if not series or not 10<=fps<=1000 or not isfinite(offset):
        raise ValueError("需要同场景资源采样、时间偏移和 10–1000 目标帧率。")
    frames = []
    chains = set()
    for i,r in enumerate(DictReader(StringIO(data.decode("utf-8-sig")))):
        if i>=200000:
            raise ValueError("单次最多 20 万帧。")
        t = float(r.get("TimeInSeconds") or r.get("seconds") or "nan")+offset
        ms = float(r.get("msBetweenPresents") or r.get("frame_ms") or "nan")
        if not isfinite(t) or not isfinite(ms) or ms<=0:
            raise ValueError("CSV 需要单个游戏的 seconds,frame_ms 或 PresentMon v1 时间与帧间隔。")
        chains.add((r.get("ProcessID"),r.get("SwapChainAddress")))
        if len(chains)>1:
            raise ValueError("请先筛选同一进程和交换链。")
        if ms>2000/fps and 0<=t<=series[-1]["second"]:
            frames.append((ms,t))
    if not frames:
        return "重叠时间段没有超过两倍目标帧间隔的样本。请检查时间偏移和帧率。"
    from bisect import bisect_left
    stamps = [r["second"] for r in series]
    lines = [f"{len(frames)} 个长帧 · 列出最慢 10 个。采样同窗只代表相关性。"]
    for ms,t in sorted(frames,reverse=True)[:10]:
        row = series[bisect_left(stamps,t)]
        apps = sorted(row["apps"].items(),key=lambda x:-x[1][0])[:3]
        lines.append(f"{t:.3f}s · {ms:.2f}ms · 最忙核心 {row['core']}% · 内存 {row['ram']}% · "
                     f"磁盘 {row['disk']} MiB/s · "+" ".join(f"{k} {v[0]}%" for k,v in apps))
    return "\n".join(lines)


def dependencies(files):
    groups = defaultdict(set)
    needed = set()
    skipped = 0
    for name,data in files.items():
        text = data.decode("utf-8-sig")
        if name=="package.json":
            needed.update(["node","npm"])
            doc = json.loads(text)
            for field in ("dependencies","devDependencies","peerDependencies"):
                for pkg,version in doc.get(field,{}).items():
                    if re.fullmatch(r"[@\w./-]{1,100}",pkg) and re.fullmatch(r"[~^<>=\d.* -]{1,40}",str(version)):
                        groups["npm "+pkg].add(str(version))
                    else:
                        skipped += 1
        elif name in {"pom.xml","build.gradle","build.gradle.kts"}:
            needed.update(["java","javac","mvn" if name=="pom.xml" else "gradle"])
        elif name=="pyproject.toml" or name.endswith(".txt"):
            needed.update(["python","pip"])
            if name=="pyproject.toml":
                import tomllib
                lines = tomllib.loads(text).get("project",{}).get("dependencies",[])
            else:
                lines = text.splitlines()
            for entry in lines:
                line = entry.split("#")[0].strip()
                if not line:
                    continue
                match = re.fullmatch(r"([\w.-]+)\s*([<>=!,~.\d* ]*)",line)
                if match:
                    groups["Python "+re.sub("[-_.]+","-",match[1].lower())].add(match[2] or "未固定")
                else:
                    skipped += 1
        else:
            raise ValueError("请选择依赖清单。")
    lines = ["仅分析清单，不运行项目脚本。跳过复杂依赖 "+str(skipped)+" 条。"]
    lines += [app+(" · PATH 可定位" if shutil.which(app) else " · PATH 未定位") for app in sorted(needed)]
    for name,versions in sorted(groups.items())[:300]:
        lines.append(name+" "+", ".join(sorted(versions))+(" · 多个约束，需检查兼容性" if len(versions)>1 else ""))
    if "python" in needed:
        lines.append("Python · 先用任务中心创建独立虚拟环境，再核对解释器、包来源和版本。")
    if "node" in needed:
        lines.append("Node · 核对 engines 与锁文件，在项目副本中准备依赖。")
    if "java" in needed:
        lines.append("Java · 检查 JDK 主版本和所选项目构建工具。")
    return "\n".join(lines)


def preferences(data):
    # Only selected presentation settings. Never export arbitrary nested application state.
    obj = json.loads(data)
    if type(obj) is not dict:
        raise ValueError("请选择标准 JSON 配置对象。")
    allowed = {"editor.fontSize":(8,96),"editor.tabSize":(1,16),"window.zoomLevel":(-8,8)}
    keep = {k:v for k,v in obj.items() if k in allowed and type(v) is int and allowed[k][0]<=v<=allowed[k][1]}
    for k in ("editor.minimap.enabled","editor.insertSpaces","editor.formatOnSave","files.trimTrailingWhitespace"):
        if type(obj.get(k)) is bool:
            keep[k] = obj[k]
    if obj.get("editor.wordWrap") in ("off","on","wordWrapColumn","bounded"):
        keep["editor.wordWrap"] = obj["editor.wordWrap"]
    if not keep:
        raise ValueError("未找到支持的编辑器外观和格式选项。")
    return json.dumps(keep,ensure_ascii=False,indent=2)


def network_csv(data):
    from ..companion.games import network
    samples = []
    for r in DictReader(StringIO(data.decode("utf-8-sig"))):
        n = float(r["rtt_ms"])
        if (not 0<=n<=5000 and n!=-1) or len(samples)>=10000:
            raise ValueError("RTT 需为 0–5000 或超时 -1，最多 10000 行。")
        samples.append(n)
    values = [v for v in samples if v>=0]
    return network(samples,0,None)+("\n中位数 %.1f ms"%median(values) if values else "")
