"""Short foreground samples. Compare the same device and clock under similar load."""
from collections import defaultdict
from statistics import mean
import time

from ..performance_tuning import read_hardware_sensors
from .diagnose import number
from .report import Entry, Report

UNITS = {"Clock": "MHz", "Load": "%", "Temperature": "°C", "Power": "W"}


def frame(rows):
    values = {}
    for r in rows:
        kind = r.get("SensorType")
        identifier = str(r.get("Identifier") or "").strip("/").casefold()
        parts = identifier.split("/")
        if len(parts) < 4 or kind not in UNITS or not any(s in parts[0] for s in ("cpu", "gpu")):
            continue
        if not number(r.get("Value"), 0, {"Load": 100, "Clock": 20000, "Power": 3000, "Temperature": 160}[kind]):
            continue
        device = "/".join(parts[:2])
        values[device, kind, identifier, str(r.get("Name") or kind)] = r["Value"]
    return values


def analyze(frames):
    report = Report()
    series = defaultdict(list)
    for i, current in enumerate(frames):
        for key, value in current.items():
            series[key].append((i, value))
    if not series:
        report.notes.append("未取得传感器。请检查 LibreHardwareMonitor 是否正在运行且提供 WMI 数据。")
        return report
    for (device, kind, key, name), points in sorted(series.items()):
        values = [p[1] for p in points]
        report.rows.append(Entry("传感器", key, f"{device} · {name}",
                                 f"最低 {min(values):.1f} · 平均 {mean(values):.1f} · 最高 {max(values):.1f} {UNITS[kind]}",
                                 "按采样顺序  " + " → ".join(f"#{i+1} {v:.1f}" for i, v in points)))
    if all(frames) and all(f.keys() == frames[0].keys() for f in frames):
        report.complete.add("传感器")
    else:
        report.notes.append("采样中途有缺失，仅展示取得的读数。")
    report.notes.append(f"共 {len(frames)} 轮。仅显示能够取得的传感器数据。")
    for device in sorted({k[0] for k in series}):
        def select(kind):
            return [key for key in series if key[0] == device and key[1] == kind]
        temps = select("Temperature")
        clocks = [k for k in select("Clock") if "core" in k[-1].lower()]
        loads = [k for k in select("Load") if k[-1].lower() in ("cpu total", "gpu core", "gpu 3d")]
        clue = False
        for early, late in zip(frames, frames[1:]):
            shared = early.keys() & late.keys()
            busy = any(k in shared and min(early[k], late[k]) >= 80 for k in loads)
            hotter = any(k in shared and late[k] >= 80 and late[k]-early[k] >= 3 for k in temps)
            slower = any(k in shared and early[k] > 0 and 0 < late[k] <= early[k]*.85 for k in clocks)
            if busy and hotter and slower:
                clue = True
                break
        if clue:
            report.notes.append(device+" · 发现高负载下温升伴随频率下降。保持相同任务复测，检查通风和电源策略。")
        elif not (temps and clocks and loads):
            report.notes.append(device+" · 缺少可匹配的温度、核心频率或负载，不能分析降频。")
        else:
            report.notes.append(device+" · 本次未见温升与频率下降同时满足提示条件。")
    report.notes.append("提示条件为相邻两轮负载均≥80%、温度升至≥80°C 且升幅≥3°C、同一核心频率下降≥15%。"
                        "仅用于筛选线索，无法确认热限频或硬件故障。")
    return report


def fallback():
    import psutil
    rows = []
    for name, kind, fn in (("CPU 总负载", "Load", lambda: psutil.cpu_percent(interval=.25)),
                           ("CPU 报告频率", "Clock", lambda: psutil.cpu_freq().current)):
        try:
            rows.append(dict(Identifier="/cpu-system/0/"+kind+"/0", Name=name, SensorType=kind, Value=fn()))
        except (OSError, AttributeError, NotImplementedError):
            continue
    return frame(rows)


def sample(check, reader=read_hardware_sensors, pause=time.sleep):
    frames = []
    limited = False
    for i in range(5):
        check()
        current = fallback() if limited else frame(reader())
        check()
        if i == 0 and not current:
            limited = True
            current = fallback()
            if not current:
                break
        frames.append(current)
        if i < 4:
            pause(1)
    report = analyze(frames)
    if limited and frames:
        report.notes.insert(0, "未读到 LibreHardwareMonitor 传感器，改用系统 CPU 读数。频率可能仅为标称值。")
    return report
