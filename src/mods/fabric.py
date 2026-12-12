"""Fabric client metadata checks. No class loading or extraction to the filesystem."""
import io
import json
import re
from zipfile import BadZipFile, ZipFile

from .solver import Conflict


def version(value):
    core, sep, pre = value.split("+", 1)[0].partition("-")
    if not re.fullmatch(r"\d+(?:\.\d+){0,4}", core):
        raise ValueError("不支持的版本格式：" + value[:80])
    suffix = tuple((0, int(s)) if s.isdigit() else (1, s) for s in pre.split("."))
    parts = tuple(map(int, core.split(".")))
    return parts + (0,) * (5 - len(parts)), not sep, suffix


def _test(actual, clause):
    if clause in ("*", "x", "X"):
        return True
    op, ref = re.fullmatch(r"(>=|<=|>|<|=|~|\^)?(.+)", clause).groups()
    if not op or op == "=":
        if re.fullmatch(r"(?:\d+\.)+[xX*]", ref):
            nums = tuple(map(int, ref.split(".")[:-1]))
            return version(actual)[0][:len(nums)] == nums
        if actual == ref:
            return True
        return version(actual) == version(ref)
    a, b = version(actual), version(ref)
    if op in ("^", "~"):
        width = 1 if op == "^" else 2
        return a >= b and a[0][:width] == b[0][:width]
    return {">": a > b, ">=": a >= b, "<": a < b, "<=": a <= b}[op]


def matches(actual, rule):
    rules = rule if isinstance(rule, list) else [rule]
    if not rules or not all(isinstance(r, str) and r.strip() for r in rules):
        raise ValueError("依赖条件格式错误")
    return any(all(_test(actual, c) for c in r.split()) for r in rules)


def read_jar(data):
    records = []
    remaining = 128 * 1024 * 1024

    def inspect(blob, depth):
        nonlocal remaining
        if depth > 4 or len(records) >= 256:
            raise ValueError("嵌套 JAR 超出上限")
        with ZipFile(io.BytesIO(blob)) as archive:
            if archive.namelist().count("fabric.mod.json") != 1:
                raise ValueError("缺失或重复的 fabric.mod.json")
            def bounded(name, limit):
                nonlocal remaining
                size = archive.getinfo(name).file_size
                if size > min(remaining, limit):
                    raise ValueError("内嵌文件过大")
                remaining -= size
                return archive.read(name)

            meta = json.loads(bounded("fabric.mod.json", 1024 * 1024))
            if (meta.get("schemaVersion") != 1 or not re.fullmatch("[a-z][a-z0-9_-]{1,63}", meta["id"])
                    or not isinstance(meta["version"], str) or not 0 < len(meta["version"]) <= 160
                    or not meta["version"].isprintable()):
                raise ValueError("无法确认 Fabric 模组信息")
            if meta.get("environment") == "server":
                if depth:
                    return
                raise Conflict(f"{meta['id']} 仅支持服务端")
            records.append({k: meta[k] for k in ("id", "version", "depends", "breaks", "provides",
                                                  "conflicts", "recommends") if k in meta})
            for nested in meta.get("jars", []):
                inspect(bounded(nested["file"], 48 * 1024 * 1024), depth + 1)

    try:
        inspect(data, 0)
    except (BadZipFile, KeyError, TypeError, AttributeError, RuntimeError) as exc:
        raise ValueError("无法读取 Fabric JAR 元数据") from exc
    return records


def validate(jars, runtime):
    """jars maps a local artifact identity to its outer and embedded Fabric declarations."""
    active = {}
    warnings = []
    for records in jars.values():
        main = records[0]
        if main["id"] in active or main["id"] in runtime:
            raise Conflict("重复 MOD：" + main["id"])
        active[main["id"]] = main
    roots = set(active)
    for records in jars.values():
        for item in records[1:]:
            key = item["id"]
            if key in roots:
                continue
            if key in active and item["version"] != active[key]["version"]:
                warnings.append(f"{key} 内嵌版本重叠，需启动验证")
                if version(item["version"]) <= version(active[key]["version"]):
                    continue
            active[key] = item
    found = {**runtime, **{k: v["version"] for k, v in active.items()}}
    for item in active.values():
        for alias in item.get("provides", []):
            found.setdefault(alias, item["version"])
    for key, item in active.items():
        for kind in ("depends", "breaks", "conflicts", "recommends"):
            for dep, rule in item.get(kind, {}).items():
                if dep == "java" and dep not in runtime:
                    warnings.append(f"{key} 要求 Java {rule}，未确认本机运行时")
                    continue
                try:
                    hit = dep in found and matches(found[dep], rule)
                except ValueError as exc:
                    if kind in ("depends", "breaks"):
                        raise Conflict(f"{key} → {dep} 条件无法核验：{exc}") from exc
                    warnings.append(f"{key} → {dep} 建议条件未知")
                    continue
                if hit != (kind in ("depends", "recommends")):
                    msg = f"{key} {kind} {dep} {rule}，当前 {found.get(dep, '缺少')}"
                    if kind in ("depends", "breaks"):
                        raise Conflict(msg)
                    warnings.append(msg)
    return list(dict.fromkeys(warnings))
