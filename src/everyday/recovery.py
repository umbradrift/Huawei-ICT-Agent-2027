"""Bounded search and reversible moves of user application data. No permanent delete."""

import json
import os
import re
import sqlite3
import stat
from contextlib import closing
from dataclasses import dataclass
from hashlib import sha256
from pathlib import Path
from uuid import uuid4

from ..assistant.outputs import LIMIT, publish, safe_name
from ..assistant.transfer import DATA, unpack_backup
from ..disk_space import root_path
from ..file_agent import _checked_path, _identity
from ..file_insights import read_checked, scan
from ..software_inventory import PROTECTED

CONFIG = {".ini", ".cfg", ".toml", ".json", ".conf", ".yaml", ".yml"}
AUTOSAVE = {".asd", ".wbk", ".bak", ".tmp"}
CACHE = {"cache", "caches", "code cache", "gpucache", "logs", "log", "temp", "tmp", "crashdumps"}


def application_roots():
    return [root_path(os.environ[k]) for k in ("APPDATA", "LOCALAPPDATA") if os.environ.get(k)]


def app_folder(path, roots):
    for base in roots:
        if path.is_relative_to(base):
            rel = path.relative_to(base).parts
            if len(rel) < 2 or rel[0].casefold() in {"microsoft", "windows", "packages", "temp", "programs"}:
                continue
            if not PROTECTED.search(rel[0]):
                return base / rel[0]
    raise ValueError("仅支持个人 AppData 下普通软件的配置或缓存，系统目录不处理。")


def leftovers(name, roots):
    name = name.strip()
    if not re.fullmatch(r"[\w][\w .()+-]{1,79}", name) or name.endswith(".") or PROTECTED.search(name):
        raise ValueError("请填写普通应用的准确目录名。")
    found = []
    for base in roots:
        folder = base / name
        app_folder(folder / "candidate", roots)
        if not folder.exists():
            continue
        _checked_path(base, folder)
        for child in sorted(folder.iterdir()):
            if len(found) >= 100:
                break
            try:
                info = _checked_path(base, child)
            except OSError:
                continue
            if (stat.S_ISDIR(info.st_mode) and child.name.casefold() in CACHE) or (
                stat.S_ISREG(info.st_mode) and child.suffix.casefold() in CONFIG
            ):
                found.append(child)
    return found


def fingerprint(path):
    parent = root_path(path.parent)
    first = _checked_path(parent, path)
    if stat.S_ISREG(first.st_mode):
        rows = [(path, first)]
        dirs = []
    elif stat.S_ISDIR(first.st_mode):
        rows, dirs = [], []

        def fail(exc):
            raise exc

        for folder, children, files in os.walk(path, onerror=fail):
            if len(rows) + len(dirs) + len(children) + len(files) > 1500:
                raise ValueError("目录超过 1500 项，请转到磁盘助手。")
            for name in children:
                p = Path(folder) / name
                _checked_path(parent, p)
                dirs.append(p.relative_to(path).as_posix())
            for name in files:
                p = Path(folder) / name
                rows.append((p, _checked_path(parent, p)))
    else:
        raise ValueError("仅支持普通文件或目录。")
    used, hashes = 0, []
    for file, info in sorted(rows):
        if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1:
            raise ValueError("遇到特殊文件或硬链接，停止移动。")
        value = read_checked(parent, file, info, LIMIT - used, digest=True)
        used += info.st_size
        hashes.append((file.relative_to(path).as_posix(), value))
    digest = sha256(json.dumps([sorted(dirs), hashes]).encode()).hexdigest()
    return {"files": len(rows), "size": used, "digest": digest, "identity": list(_identity(first)[:2])}


@dataclass(frozen=True)
class Move:
    original: Path
    saved: Path
    stamp: dict
    reason: str

    def describe(self):
        return (
            f"{self.reason}\n原位置  {self.original}\n暂存位置  {self.saved}\n"
            f"共 {self.stamp['files']} 个文件，{self.stamp['size']:,} 字节。\n"
            f"清单摘要  {self.stamp['digest']}\n"
            "先关闭应用。暂存只改名，不释放磁盘空间。若应用生成新文件，恢复前请另存新文件。"
        )


class Shelter:
    def __init__(self, path, roots=None):
        self.path = path
        self.roots = application_roots() if roots is None else [root_path(p) for p in roots]
        with closing(sqlite3.connect(path)) as db, db:
            db.execute("""CREATE TABLE IF NOT EXISTS held (
                id TEXT PRIMARY KEY, old TEXT, saved TEXT, stamp TEXT, reason TEXT,
                state TEXT, created TEXT DEFAULT CURRENT_TIMESTAMP)""")

    def preview(self, original, reason):
        original = Path(original).absolute()
        app_folder(original, self.roots)
        info = _checked_path(root_path(original.parent), original)
        config = stat.S_ISREG(info.st_mode) and original.suffix.casefold() in CONFIG
        cache = stat.S_ISDIR(info.st_mode) and original.name.casefold() in CACHE
        if not (config or cache) or original.name.startswith("ICT-held-"):
            raise ValueError("只处理常见配置文件或已知缓存目录。")
        return Move(original, original.with_name("ICT-held-" + uuid4().hex), fingerprint(original), reason)

    def history(self):
        with closing(sqlite3.connect(self.path)) as db:
            return db.execute("SELECT id,old,reason,state,created FROM held ORDER BY rowid DESC").fetchall()

    def get(self, key):
        with closing(sqlite3.connect(self.path)) as db:
            row = db.execute("SELECT old,saved,stamp,reason,state FROM held WHERE id=?", (key,)).fetchone()
        if not row:
            raise ValueError("未找到暂存记录。")
        return Move(Path(row[0]), Path(row[1]), json.loads(row[2]), row[3]), row[4]

    def _locations(self, plan):
        old, saved = plan.original, plan.saved
        app_folder(old, self.roots)
        if (
            saved.parent != old.parent
            or not re.fullmatch("ICT-held-[a-f0-9]{32}", saved.name)
            or old.name.startswith("ICT-held-")
            or ".." in old.parts
            or (old.suffix.casefold() not in CONFIG and old.name.casefold() not in CACHE)
        ):
            raise ValueError("无法核对暂存位置。")
        return old, saved

    def _check(self, plan, reverse):
        old, saved = self._locations(plan)
        src, dest = (saved, old) if reverse else (old, saved)
        if os.path.lexists(dest) or fingerprint(src) != plan.stamp:
            raise ValueError("目标被占用或内容有变，未覆盖。")
        return src, dest

    def _change(self, key, before, after):
        with closing(sqlite3.connect(self.path)) as db, db:
            if (
                db.execute("UPDATE held SET state=? WHERE id=? AND state=?", (after, key, before)).rowcount
                != 1
            ):
                raise ValueError("记录已变化，请刷新。")

    def apply(self, plan, *, confirmed=False):
        if confirmed is not True or self.preview(plan.original, plan.reason).stamp != plan.stamp:
            raise ValueError("请重新预览并确认。")
        src, dest = self._check(plan, False)
        key = uuid4().hex
        with closing(sqlite3.connect(self.path)) as db, db:
            db.execute(
                "INSERT INTO held(id,old,saved,stamp,reason,state) VALUES(?,?,?,?,?,'moving')",
                (key, str(src), str(dest), json.dumps(plan.stamp), plan.reason),
            )
        src.rename(dest)
        self._check(plan, True)
        self._change(key, "moving", "held")
        return key

    def reconcile(self, key):
        plan, state = self.get(key)
        if state == "recycling":
            self._locations(plan)
            if not os.path.lexists(plan.saved) or fingerprint(plan.saved) != plan.stamp:
                raise ValueError("未能确认之前的回收结果，请在系统回收站人工核对。")
            self._change(key, state, "held")
        if state in ("moving", "restoring"):
            exists = os.path.lexists(plan.saved)
            self._check(plan, exists)
            self._change(key, state, "held" if exists else "restored")
        return self.get(key)

    def recycle_cache(self, key, *, confirmed=False):
        plan, state = self.get(key)
        if (
            confirmed is not True
            or state != "held"
            or plan.original.name.casefold() not in {"cache", "caches", "code cache", "gpucache"}
            or plan.reason != "暂存卸载残留"
            or not plan.saved.is_dir()
        ):
            raise ValueError("仅支持已暂存的卸载缓存，配置和普通文件保留。")
        self._locations(plan)
        from send2trash import send2trash

        if fingerprint(plan.saved) != plan.stamp:
            raise ValueError("缓存已变化，停止清理。")
        self._change(key, "held", "recycling")
        try:
            send2trash(str(plan.saved))
        except Exception:
            if os.path.lexists(plan.saved):
                self._change(key, "recycling", "held")
            raise
        if os.path.lexists(plan.saved):
            self._change(key, "recycling", "held")
            raise ValueError("缓存仍在暂存目录，请核对。")
        self._change(key, "recycling", "recycled")

    def restore(self, key, *, confirmed=False):
        plan, state = self.get(key)
        if confirmed is not True or state != "held":
            raise ValueError("请先核对当前暂存记录。")
        src, dest = self._check(plan, True)
        self._change(key, "held", "restoring")
        src.rename(dest)
        self._check(plan, False)
        self._change(key, "restoring", "restored")


@dataclass(frozen=True)
class Candidate:
    path: Path
    name: str
    identity: tuple
    origin: str


def find_missing(query, roots=(), recycled=(), recent=()):
    if not query.strip():
        raise ValueError("请输入文件名片段。")
    matches, errors = [], []

    def include(p, name, info, source):
        if query.casefold() not in name.casefold() or info.st_size > LIMIT:
            return
        if not stat.S_ISREG(info.st_mode) or Path(name).suffix.lower() not in DATA | AUTOSAVE | {".zip"}:
            return
        matches.append(Candidate(p, name, _identity(info), source))

    for folder in roots:
        for p, info in scan(root_path(folder), errors):
            include(p, p.name, info, "自动保存或备份" if p.suffix.lower() in AUTOSAVE else "选定目录")
    for item in recent:
        try:
            p = Path(item["path"])
            if p.is_absolute() and query.casefold() in p.name.casefold():
                include(p, p.name, _checked_path(root_path(p.parent), p), "近期文件")
        except (KeyError, OSError, ValueError, TypeError):
            errors.append("近期记录已失效")
    for item in recycled:
        try:
            p = Path(item["path"])
            if not p.is_absolute() or "$recycle.bin" not in {s.casefold() for s in p.parts}:
                continue
            name = safe_name(item["name"])
            if "/" in name:
                continue
            if p.suffix and not name.casefold().endswith(p.suffix.casefold()):
                name = safe_name(name + p.suffix)
            if query.casefold() in name.casefold():
                include(p, name, _checked_path(root_path(p.parent), p), "回收站")
        except (KeyError, OSError, ValueError, TypeError):
            errors.append("跳过一个回收站项目")
    return sorted(matches, key=lambda c: -c.identity[3])[:100], bool(errors) or len(matches) > 100


def recover(ctx, item, *, archive=False):
    name = safe_name(item.name)
    if "/" in name or Path(name).suffix.lower() not in DATA | AUTOSAVE | {".zip"}:
        raise ValueError("不支持恢复该文件类型。")
    parent = root_path(item.path.parent)
    info = _checked_path(parent, item.path)
    if _identity(info) != item.identity:
        raise ValueError("候选文件已变化，请重新查找。")
    data = read_checked(parent, item.path, info, LIMIT)
    return publish(ctx, unpack_backup(data) if archive else {name: data}, "已找回副本，原位置未变")
