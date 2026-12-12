"""Local graphics profiles and comparisons. No launch options or arbitrary settings exposed."""
from contextlib import closing
from hashlib import sha256
import json
from pathlib import Path
import re
import sqlite3
from statistics import mean

from ..assistant.outputs import inputs
from ..disk_space import root_path
from ..file_insights import MIB, extract, read_checked, scan

KEYS = {
    "渲染距离": "renderdistance viewdistance",
    "模拟距离": "simulationdistance",
    "垂直同步": "vsync enablevsync busevsync setting.mat_vsync",
    "帧率上限": "frameratelimit fps_max maxfps fpslimit",
    "全屏": "fullscreen fullscreenmode setting.fullscreen",
    "宽度": "resolutionsizex width setting.defaultres overridewidth",
    "高度": "resolutionsizey height setting.defaultresheight overrideheight",
    "渲染比例": "sg.resolutionquality resolutionscale renderscale",
    "阴影": "sg.shadowquality shadowquality setting.csm_quality",
    "纹理": "sg.texturequality texturequality",
    "抗锯齿": "sg.antialiasingquality antialiasing",
    "特效": "sg.effectsquality effectsquality",
    "图形质量": "graphicsmode fancygraphics quality",
}
ALIASES = {key: label for label, names in KEYS.items() for key in names.split()}
NAMES = {"gameusersettings.ini","options.txt","cs2_video.txt","video.txt","settings.json","graphics.ini"}
MODS = {".jar",".pak",".zip",".dll",".esm",".esp",".esl",".asi",".utoc",".ucas"}
VALUE = re.compile(r"(?i)(?:-?\d{1,6}(?:\.\d{1,8})?|true|false|low|medium|high|ultra|off|on|fancy|fast)")
PAIR = re.compile(r'''^\s*["']?([\w.]+)["']?(?:\s*[=:]\s*|\s+)["']?([^"'#;\s,]+)''')


def settings(name, data):
    text = extract(data, ".txt")
    result, ambiguous = {}, set()
    def add(k, v):
        key = ALIASES.get(k.casefold())
        value = str(v).lower()
        if key and VALUE.fullmatch(value):
            if key in result and result[key] != value:
                ambiguous.add(key)
            result[key] = value

    if name.lower().endswith(".json"):
        def pairs(items):
            for k, v in items:
                if type(v) in (int, float, str, bool):
                    add(k, v)
            return {}
        json.loads(text, object_pairs_hook=pairs)
    else:
        for line in text.splitlines():
            m = PAIR.match(line)
            if m:
                add(*m.groups())
    for key in ambiguous:
        result[key] = "多个值，需核对"
    return result


def inspect_folder(folder, check):
    root = root_path(folder)
    errors, configs, mods = [], {}, {}
    budget = 384*MIB
    for path, info in scan(root, errors):
        check()
        rel = path.relative_to(root)
        if path.name.lower() in NAMES:
            if len(configs) >= 30:
                raise ValueError("配置候选过多，请选择单个游戏目录。")
            try:
                values = settings(path.name, read_checked(root, path, info, 2*MIB))
                if values:
                    configs[rel.as_posix()] = values
            except (OSError, ValueError, RecursionError):
                errors.append("无法读取部分配置")
        if path.suffix.lower() in MODS and any(p.lower() in {"mods","plugins","~mods","addons"} for p in rel.parts[:-1]):
            if len(mods) >= 1000:
                raise ValueError("MOD 数量过多，请缩小目录。")
            if info.st_size <= budget:
                digest = read_checked(root, path, info, budget, digest=True)
                budget -= info.st_size
            else:
                digest = f"仅元数据 {info.st_size} / {info.st_mtime_ns}"
            mods[rel.as_posix()] = digest
    return {"root":sha256(str(root).encode()).hexdigest(),"configs":configs,"mods":mods,"partial":bool(errors)}


def compare(old, new):
    if old["root"] != new["root"]:
        raise ValueError("目录不同，请重新选择同一个游戏目录。")
    if old["partial"] or new["partial"]:
        raise ValueError("有一次扫描不完整，不推断项目被删除。")
    lines = [f"版本  {old['version']} → {new['version']}"]
    for section in ("configs", "mods"):
        for path in sorted(old[section].keys() | new[section].keys()):
            a, b = old[section].get(path), new[section].get(path)
            if a == b:
                continue
            if a is None or b is None:
                lines.append(("新增  " if a is None else "不再列出  ") + path)
            elif section == "mods":
                lines.append("MOD 变化  "+path)
            else:
                for k in sorted(a.keys() | b.keys()):
                    if a.get(k) != b.get(k):
                        lines.append(f"{path} · {k}  {a.get(k,'未记录')} → {b.get(k,'未记录')}")
    if len(lines) == 1:
        lines.append("未发现可见配置或 MOD 变化。")
    if old["version"] != new["version"] and new["mods"]:
        lines.append("版本已变更，逐项核对 MOD 声明的兼容范围。文件未变也不代表兼容。")
    return "\n".join(lines)


def profile_text(data):
    lines = [f"版本  {data['version']} · 目标 {data['fps']} FPS",
             "扫描不完整，不能用于更新对比。" if data["partial"] else "已扫描所选目录。",
             f"配置 {len(data['configs'])} 份 · MOD 候选 {len(data['mods'])} 个"]
    for name, fields in data["configs"].items():
        lines.append(name+"\n"+" · ".join(f"{k} {v}" for k,v in fields.items()))
    lines.extend(k + ("（仅元数据）" if v.startswith("仅") else "") for k,v in data["mods"].items())
    return "\n".join(lines)


def fit(hardware, width, height, target, actual=None, cpu=None, gpu=None):
    if not (320<=width<=16384 and 200<=height<=16384 and 10<=target<=1000):
        raise ValueError("分辨率或目标帧率不在支持范围。")
    if any(v is not None and not 0<=v<=100 for v in (cpu,gpu)) or actual is not None and not 0<actual<=2000:
        raise ValueError("请核对实测帧率及占用百分比。")
    rows = [f"CPU  {hardware['cpu']}\nGPU  {'、'.join(hardware['gpu']) or '未取得'}",
            f"{width} × {height} · {target} FPS · 每帧预算 {1000/target:.2f} ms",
            f"目标像素吞吐 {width*height*target/1e6:.1f} 百万像素/秒，仅用于同场景比较。"]
    if actual is None:
        rows.append("仅凭型号无法确定瓶颈，请先在固定场景采集基线。")
    elif actual>=target:
        rows.append("均帧达到目标，先检查低帧和帧时间波动。")
    elif gpu is not None and gpu>=95:
        rows.append(f"GPU 高负载，可先试 90% 渲染比例（约 {round(width*.9)}×{round(height*.9)}），对比画面与低帧。")
    elif cpu is not None and cpu>=80 and gpu is not None and gpu<85:
        rows.append("CPU 总负载较高，先单独降低视距或模拟密度，复测主线程负载。")
    else:
        rows.append("证据不足，先检查帧率限制、垂直同步和电源策略，不推断硬件故障。")
    return "\n".join(rows)


def crash_logs(ctx):
    rules = [
        ("显存或内存",r"outofmemory|out of (?:video )?memory|allocation failed|显存不足","对照资源峰值，试降纹理或减少并行程序。"),
        ("图形设备",r"dxgi_error_device|device (?:hung|removed|lost)|gpu crash","核对近期驱动变化和图形接口。"),
        ("运行库",r"vcruntime|msvcp\d+|ucrtbase|unsupportedclassversion|classnotfound","核对启动器指定的运行库和 Java 版本，不单独下载 DLL。"),
        ("MOD",r"mixin.*(?:failed|error)|incompatible mods|modloadingexception|missing dependencies","备份后核对 MOD 版本、依赖和最近变化。"),
        ("文件访问",r"access denied|permission denied|拒绝访问","检查目录权限和文件占用。"),
    ]
    hits = []
    for name, data in inputs(ctx,{".log",".txt",".crash"},8,16*MIB).items():
        lines = extract(data,".txt").splitlines()
        for kind, pattern, tip in rules:
            found = [i for i,line in enumerate(lines,1) if re.search(pattern,line,re.I)]
            if found:
                hits.append(f"{name} · {kind} · {len(found)} 处 · 最近行号 {found[-3:]}\n{tip}")
    return "\n\n".join(hits or ["未匹配已知线索，请核对崩溃时间、系统事件和版本差异。"]) + "\n仅为日志线索，不等于已证实原因。"


def network(times, received, elapsed):
    if not times or (elapsed is not None and (elapsed<=0 or received<0)):
        raise ValueError("网络计数无效，请重新采样。")
    good = [v for v in times if 0<=v<=5000]
    diffs = [abs(a-b) for a,b in zip(times,times[1:]) if a>=0 and b>=0]
    rows = [f"有效响应 {len(good)}/{len(times)}"]
    if elapsed is not None:
        rows.append(f"全机接收 {received*8/elapsed/1e6:.2f} Mbps")
    if good:
        rows.append(f"平均往返 {mean(good):.1f} ms · 最低 {min(good)} · 最高 {max(good)} ms")
    if diffs:
        rows.append(f"相邻有效样本平均波动 {mean(diffs):.1f} ms")
    if elapsed is None:
        return "\n".join(rows+["导入的游戏延迟记录，-1 仅代表超时。"])
    if received/elapsed>2*MIB:
        rows.append("同期流量较高，核对后台下载或云同步，暂停后可在同条件复测。")
    rows.append("仅反映至固定公共站点的 ICMP 样本。未回应不等于游戏丢包，全机流量不能归因到某进程。")
    return "\n".join(rows)


def sample_network(reader, check):
    import psutil
    from time import monotonic
    start = psutil.net_io_counters().bytes_recv
    t = monotonic()
    times = []
    for _ in range(3):
        check()
        times.extend(r["ms"] for r in reader("echo"))
    return network(times, psutil.net_io_counters().bytes_recv-start, monotonic()-t)


def trials(path, game):
    if not path.is_file():
        return "没有试调历史。"
    with closing(sqlite3.connect(path)) as db:
        rows = db.execute("""SELECT utc,event,json_extract(state,'$.scene'),json_extract(state,'$.fps'),
                           json_extract(state,'$.phase') FROM tuning_events WHERE json_extract(state,'$.game')=?
                           ORDER BY rowid DESC LIMIT 30""",(game,)).fetchall()
    return "\n".join(f"{at}  {scene} · {fps} FPS · {event} / {phase}" for at,event,scene,fps,phase in rows) or "未找到对应游戏的试调记录。"
