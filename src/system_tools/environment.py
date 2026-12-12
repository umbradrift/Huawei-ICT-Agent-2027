"""Inspect runtime order without launching discovered executables. Limit edits to exact user duplicates."""
from contextlib import closing
import ctypes as ct
from ctypes import wintypes as wt
from dataclasses import dataclass
from hashlib import sha256
import json
import os
from pathlib import Path
import sqlite3

from ..disk_space import root_path
from ..file_agent import _checked_path
from ..windows_settings import require_windows
from .report import Entry, Report

RUNTIMES = ("python.exe", "python3.exe", "py.exe", "java.exe", "javac.exe", "node.exe", "npm.cmd")
HOMES = ("JAVA_HOME", "JDK_HOME", "PYTHONHOME", "VIRTUAL_ENV", "CONDA_PREFIX", "NVM_HOME", "NVM_SYMLINK")


def version(path):
    if os.name != "nt" or path.suffix.lower() != ".exe":
        return "未读版本"
    api = ct.WinDLL("version.dll", winmode=0x800)
    api.GetFileVersionInfoSizeW.argtypes = [wt.LPCWSTR, ct.POINTER(wt.DWORD)]
    api.GetFileVersionInfoW.argtypes = [wt.LPCWSTR, wt.DWORD, wt.DWORD, ct.c_void_p]
    api.VerQueryValueW.argtypes = [ct.c_void_p, wt.LPCWSTR, ct.POINTER(ct.c_void_p), ct.POINTER(wt.UINT)]
    size = api.GetFileVersionInfoSizeW(str(path), None)
    if not 0 < size <= 4*1024*1024:
        return "无版本信息"
    raw = ct.create_string_buffer(size)
    ptr, length = ct.c_void_p(), wt.UINT()
    if (not api.GetFileVersionInfoW(str(path), 0, size, raw) or
            not api.VerQueryValueW(raw, "\\", ct.byref(ptr), ct.byref(length)) or length.value < 16):
        return "版本不可读"
    values = ct.cast(ptr, ct.POINTER(wt.DWORD))
    if values[0] != 0xFEEF04BD:
        return "未知版本格式"
    hi, lo = values[2], values[3]
    return f"{hi>>16}.{hi&65535}.{lo>>16}.{lo&65535}"


def inspect_environment(env=None, separator=None, read_version=version):
    env = os.environ if env is None else env
    report = Report(complete={"运行环境", "搜索路径", "工具候选"})
    for name in HOMES:
        report.rows.append(Entry("运行环境", name, name, "已配置" if env.get(name) else "未设置",
                                 "只报告是否配置，不展示变量值。未设置不一定影响使用。"))
    seen, found = {}, {}
    parts = env.get("PATH", "").split(separator or os.pathsep)
    if len(parts) > 256:
        report.notes.append("路径超过 256 段，仅查看前 256 段。")
        report.complete.difference_update({"搜索路径", "工具候选"})
    for i, raw in enumerate(parts[:256], 1):
        path = Path(raw.strip('"'))
        label = f"第 {i} 段"
        key = os.path.normcase(str(path))
        status = "空段、相对位置或网络路径，未访问"
        if key in seen:
            status = f"与第 {seen[key]} 段重复"
        elif path.is_absolute() and not str(path).startswith(("\\\\", "//")) and ".." not in path.parts:
            seen[key] = i
            try:
                root = root_path(path)
                status = "本机目录可读"
                for exe in RUNTIMES:
                    candidate = root / exe
                    try:
                        _checked_path(root, candidate)
                        if not candidate.is_file():
                            continue
                        v = read_version(candidate)
                    except FileNotFoundError:
                        continue
                    except (OSError, ValueError):
                        status = "有链接或不可读项，未完全检查"
                        continue
                    order = found.setdefault(exe, i)
                    note = f"首个候选在第 {order} 段" if order != i else "首个可读候选"
                    report.rows.append(Entry("工具候选", f"{i}-{exe}", exe, f"{v} · {label} · {note}",
                                             str(candidate)+"\n仅查文件和版本资源，未启动该程序。"))
            except (OSError, ValueError):
                status = "不存在、不可读或非普通本机目录"
        report.rows.append(Entry("搜索路径", str(i), label, status,
                                 "仅本机查看。请在环境变量编辑器中核对对应目录。"))
    if not found:
        report.notes.append("未在可读路径中找到常用 Python、Java、Node 工具。")
    report.notes.append("当前进程 PATH 可能与新终端不同。候选顺序不包含别名、启动器规则和当前工作目录。")
    return report


class UserPath:
    def read(self):
        require_windows()
        import winreg
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, "Environment") as key:
            value, kind = winreg.QueryValueEx(key, "Path")
        if kind not in (winreg.REG_SZ, winreg.REG_EXPAND_SZ) or not value:
            raise ValueError("未检测到可编辑的用户 PATH。")
        return value, kind

    def write(self, value, kind):
        require_windows()
        import winreg
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, "Environment", 0, winreg.KEY_SET_VALUE) as key:
            winreg.SetValueEx(key, "Path", 0, kind, value)

    def notify(self):
        send = ct.WinDLL("user32").SendMessageTimeoutW
        send.argtypes = [wt.HWND, wt.UINT, wt.WPARAM, wt.LPCWSTR, wt.UINT, wt.UINT, ct.c_void_p]
        send.restype = ct.c_ssize_t
        return bool(send(0xffff, 0x1a, 0, "Environment", 2, 1000, None))


def fingerprint(value):
    return sha256(value.encode("utf-8")).hexdigest()


@dataclass(frozen=True)
class Edit:
    old: str
    new: str
    kind: int
    pairs: tuple
    restore: int = 0

    def describe(self):
        lines = ["仅当前用户 PATH · " + ("恢复重复段" if self.restore else "删除完全相同的重复段")]
        for pos, source in self.pairs:
            lines.append(f"第 {pos+1} 段与第 {source+1} 段相同")
        lines.append("不改变其他项的顺序或变量类型。变更后请新开终端复查，已有进程不会自动更新。")
        return "\n".join(lines)


def compact(value):
    if any(c in value for c in '"\r\n\0') or len(value) > 32767:
        raise ValueError("含引号、控制字符或过长的 PATH 请在系统设置中手动核对。")
    kept, first, pairs = [], {}, []
    for pos, entry in enumerate(value.split(";")):
        if entry and entry in first:
            pairs.append((pos, first[entry]))
        else:
            first[entry] = pos
            kept.append(entry)
    return ";".join(kept), tuple(pairs)


class PathSession:
    """Persist hashes and positions only. Recovery reconstructs exact duplicates from remaining entries."""
    def __init__(self, database, api):
        self.database, self.api, self.pending = database, api, None
        with closing(sqlite3.connect(database)) as db, db:
            db.execute("""CREATE TABLE IF NOT EXISTS path_changes(
                id INTEGER PRIMARY KEY AUTOINCREMENT, stamp TEXT DEFAULT CURRENT_TIMESTAMP,
                kind INTEGER, before TEXT, after TEXT, pairs TEXT, state TEXT)""")

    def preview(self):
        self.pending = None
        old, kind = self.api.read()
        new, pairs = compact(old)
        if not pairs:
            raise ValueError("当前用户 PATH 没有可自动清理的完全重复项。")
        self.pending = Edit(old, new, kind, pairs)
        return self.pending

    def history(self):
        with closing(sqlite3.connect(self.database)) as db:
            return db.execute("SELECT id,stamp,state FROM path_changes ORDER BY id DESC LIMIT 40").fetchall()

    def restore(self, key):
        self.pending = None
        with closing(sqlite3.connect(self.database)) as db:
            row = db.execute("SELECT kind,before,after,pairs,state FROM path_changes WHERE id=?", (key,)).fetchone()
        if not row or row[-1] == "已恢复":
            raise ValueError("此记录不可恢复。")
        kind, before, after, raw, _ = row
        current, typ = self.api.read()
        if typ != kind or fingerprint(current) != after:
            raise ValueError("当前 PATH 与清理后的记录不符。未写入，可能已恢复或已发生其他变化。")
        parts = current.split(";")
        pairs = tuple(tuple(pair) for pair in json.loads(raw))
        for pos, source in pairs:
            if not 0 <= source < pos <= len(parts):
                raise ValueError("历史位置异常。")
            parts.insert(pos, parts[source])
        new = ";".join(parts)
        if fingerprint(new) != before or compact(new) != (current, pairs):
            raise ValueError("无法重建原值。")
        self.pending = Edit(current, new, kind, pairs, key)
        return self.pending

    def apply(self, plan, *, confirmed=False):
        if confirmed is not True or plan is None or plan is not self.pending:
            raise ValueError("请确认当前预览。")
        self.pending = None
        if self.api.read() != (plan.old, plan.kind):
            raise ValueError("预览后 PATH 已改变。")
        with closing(sqlite3.connect(self.database)) as db, db:
            key = plan.restore
            if not key:
                key = db.execute("""INSERT INTO path_changes(kind,before,after,pairs,state)
                    VALUES(?,?,?,?,'待复核')""",
                    (plan.kind, fingerprint(plan.old), fingerprint(plan.new), json.dumps(plan.pairs))).lastrowid
        if self.api.read() != (plan.old, plan.kind):
            raise ValueError("写入前 PATH 已改变，未覆盖。")
        self.api.write(plan.new, plan.kind)
        if self.api.read() != (plan.new, plan.kind):
            raise ValueError("写后复核失败，请打开环境变量页核对。")
        with closing(sqlite3.connect(self.database)) as db, db:
            db.execute("UPDATE path_changes SET state=? WHERE id=?", ("已恢复" if plan.restore else "已复核", key))
        return self.api.notify()
