"""Only structured evidence leaves the host. Launch is not a model tool."""
from collections import Counter
from pathlib import Path
import re
import subprocess

from .prism import Prism, bounded, checked, digest, instance_name
from ..game_performance import compare


def report(instance, known, expected):
    log = instance.home / "logs" / "latest.log"
    if not log.exists():
        return {"status": "no_log", "loaded": [], "errors": []}
    with checked(log).open("rb") as stream:
        start = stream.read(1024 * 1024)
        if log.stat().st_size > len(start):
            stream.seek(max(len(start), log.stat().st_size - 1024 * 1024))
            start += b"\n" + stream.read(1024 * 1024)
    lines = start.decode(errors="replace").splitlines()
    loaded, errors, suspects = set(), Counter(), set()
    renderer = fatal = False
    for line in lines:
        match = re.match(r"^\s*[-+|\\][-+|\\ ]*([a-z0-9_-]+)\s+\S+", line)
        if match and match[1] in known:
            loaded.add(match[1])
        if "Render thread/INFO" in line and ("Created:" in line or "Reloading ResourceManager" in line):
            renderer = True
        if any(mark in line for mark in ("Incompatible mods found", "FATAL", "Game crashed",
                                         "Failed to start Minecraft", "Minecraft has crashed")):
            fatal = True
        if re.search(r"/(?:ERROR|FATAL)|Exception|Caused by|Incompatible mods found", line):
            types = re.findall(r"\b[A-Za-z]{1,48}(?:Exception|Error)\b", line)
            errors.update(types[:3] or ["error"])
            suspects.update(known.intersection(re.findall(r"[a-z][a-z0-9_-]{1,63}", line)))
    status = "failure_signal" if fatal else "render_signal" if renderer else "unknown"
    return dict(status=status, loaded=sorted(loaded & expected), unconfirmed=sorted(expected - loaded),
                errors=errors.most_common(12), suspects=sorted(suspects), log_hash=digest(log))


def observe(task):
    if not task.published:
        raise ValueError("尚未创建副本")
    known = {entry[0]["id"] for entry in task.snapshot.jars.values()}
    expected = {item["mod"] for item in task.plan["added"]}
    original = report(task.adapter, known, set())
    copy = Prism(task.adapter.target(task.published))
    current = report(copy, known | expected, expected)
    launches = [r for action, r in task.journal.events(task.task)
                if action == "launch" and r["name"] == task.published]
    if launches and launches[-1]["previous"] == current.get("log_hash"):
        current = {"status": "awaiting_new_log"}
    evidence = dict(original=original, copy=current, instance=task.published,
                    latest_crash=crash_summary(copy, known | expected))
    trials = [r for action, r in task.journal.events(task.task)
              if action == "performance" and r["name"] == task.published]
    if trials:
        evidence["performance"] = trials[-1]["result"]
    task.log("observation", evidence)
    return evidence


def launch(task, launcher, approved_name, *, spawn=subprocess.Popen):
    if not task.published or task.published != approved_name:
        raise ValueError("只能启动用户已确认的副本")
    exe = checked(Path(launcher).absolute())
    if not exe.is_file() or exe.name.lower() not in ("prismlauncher.exe", "prismlauncher"):
        raise ValueError("请选择已安装的 PrismLauncher 程序")
    target = Prism(task.adapter.target(approved_name))
    if (bounded(target.root / ".ict-owner", 128) != approved_name.encode()
            or digest(target.root / "mmc-pack.json") != digest(task.adapter.root / "mmc-pack.json")):
        raise ValueError("副本标记或组件清单已变化")
    snapshot = target.inspect()
    expected = {k: h for k, h in task.snapshot.files.items()
                if k.startswith("mods/") and k not in task.plan["disabled"]}
    expected.update({item["file"]: item["digest"] for item in task.plan["added"]})
    if (snapshot.runtime != task.plan["runtime"] or
            {k: h for k, h in snapshot.files.items() if k.startswith("mods/")} != expected):
        raise ValueError("副本 MOD 或版本已变化，拒绝自动启动")
    if (target.home / "saves").exists() and any(checked(target.home / "saves").iterdir()):
        raise ValueError("副本已有存档，停止自动调试")
    settings = bounded(target.root / "instance.cfg", 1024 * 1024).decode().casefold()
    if re.search(r"(?m)^[ \t]*(prelaunchcommand|postexitcommand|wrappercommand)[ \t]*=[ \t]*\S", settings):
        raise ValueError("副本含自定义命令，拒绝自动启动")
    prev = report(target, set(), set()).get("log_hash")
    process = spawn([str(exe), "--launch", instance_name(approved_name)], shell=False)
    task.log("launch", {"name": approved_name, "previous": prev})
    return process.pid


def isolation_groups(snapshot, keep=()):
    """Keep required providers together. Proposed groups must still pass full plan validation."""
    graph = {}
    providers = {}
    for records in snapshot.jars.values():
        key = records[0]["id"]
        graph[key] = set()
        for meta in records:
            for alias in (meta["id"], *meta.get("provides", [])):
                providers.setdefault(alias, key)
    for records in snapshot.jars.values():
        key = records[0]["id"]
        for item in records:
            for dep in item.get("depends", {}):
                if dep in providers:
                    other = providers[dep]
                    graph[key].add(other)
                    graph[other].add(key)
    groups = [[], []]
    while graph:
        todo, group = [next(iter(graph))], set()
        while todo:
            key = todo.pop()
            if key in graph:
                group.add(key)
                todo.extend(graph.pop(key))
        if not group.intersection(keep):
            min(groups, key=len).extend(sorted(group))
    return groups


def compare_performance(task, before, after):
    if not task.published:
        raise ValueError("缺少副本")
    result = compare(before, after)
    task.log("performance", {"name": task.published, "result": result})
    return result


def compare_sessions(task, tuning, first, second):
    if not first or first == second:
        raise ValueError("请选择两次不同的会话")
    def baseline(key):
        records = tuning.events(key)
        return next((r for r in records if r["event"] == "baseline"), None)
    a, b = baseline(first), baseline(second)
    if not a or not b:
        raise ValueError("两次会话都需要有效基线")
    if any(a.get(k) != b.get(k) for k in ("game", "settings", "nvidia", "conditions")):
        return {"status": "incomparable", "reason": "游戏、设置或测试条件不同"}
    return compare_performance(task, a["baseline"], b["baseline"])


def crash_summary(instance, known):
    folder = instance.home / "crash-reports"
    if not folder.exists():
        return None
    entries = [checked(p) for p in checked(folder).glob("crash-*.txt")]
    if not entries:
        return None
    last = max(entries, key=lambda p: p.stat().st_mtime_ns)
    with last.open("rb") as stream:
        text = stream.read(256 * 1024).decode(errors="replace")
    return {"modified_ns": last.stat().st_mtime_ns,
            "types": list(dict.fromkeys(re.findall(r"\b[A-Za-z]{1,48}(?:Exception|Error)\b", text)))[:10],
            "mentions": sorted(known.intersection(re.findall(r"[a-z][a-z0-9_-]{1,63}", text)))[:25]}
