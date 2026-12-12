"""Host-only transactional file deployment. A preview is never an execution token for a model."""
from contextlib import closing
from copy import deepcopy
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import sqlite3
from uuid import uuid4

from .prism import checked, bounded
from .task import fingerprint


def relative(name):
    """Windows-safe relative names even when the planning host is Linux."""
    parts = name.split("/")
    if len(parts) > 35 or len(name) > 750:
        raise ValueError("压缩包路径过长")
    for part in parts:
        if (not part or not part.isprintable() or part.endswith((" ", "."))
                or re.search(r'[<>:"\\|?*]', part)
                or re.fullmatch(r"(?i)(con|prn|aux|nul|com[1-9¹²³]|lpt[1-9¹²³])", part.split(".")[0].rstrip())):
            raise ValueError("拒绝非标准相对路径")
    return name


def target(root, name, create=False):
    path = checked(root)
    for part in relative(name).split("/"):
        if create and not path.exists():
            path.mkdir()
        if path.exists():
            checked(path)
        path = path / part
        if os.path.lexists(path):
            checked(path)
    return path


def sha(data):
    return sha256(data).hexdigest()


def current(path):
    if not os.path.lexists(path):
        return None
    return sha(bounded(path, 128 * 1024**2))


def installed(state):
    result = {}
    seen = {}
    for key, item in state.items():
        if not item["enabled"]:
            continue
        for name, value in item["files"].items():
            norm = relative(name).casefold()
            if norm in seen:
                raise ValueError(f"{seen[norm]} 和 {key} 同时写入 {name}")
            seen[norm] = key
            result[name] = value
    return result


class Deployment:
    """Immutable content store + per-root state. No new files in the game until approval."""

    def __init__(self, root, storage, game):
        self.root = checked(Path(root).absolute())
        storage = Path(storage).absolute()
        if (not self.root.is_dir() or storage.is_relative_to(self.root)
                or self.root.is_relative_to(storage) or ".." in self.root.parts + storage.parts):
            raise ValueError("游戏和助手缓存目录必须分开")
        self.game = game
        self.base = storage / sha(os.path.normcase(str(self.root)).encode())
        self.base.mkdir(mode=0o700, parents=True, exist_ok=True)
        checked(self.base)
        self.db = self.base / "ledger.sqlite3"
        if os.path.lexists(self.db):
            checked(self.db)
        with closing(sqlite3.connect(self.db)) as db:
            db.execute("CREATE TABLE IF NOT EXISTS history(id INTEGER PRIMARY KEY, utc TEXT DEFAULT CURRENT_TIMESTAMP,"
                       "status TEXT, plan TEXT)")
        self.pending = {}

    def put(self, data):
        key = sha(data)
        path = self.base / key
        if not path.exists():
            tmp = self.base / uuid4().hex
            with tmp.open("xb") as out:
                out.write(data)
            tmp.replace(path)
        if current(path) != key:
            raise ValueError("缓存校验失败")
        return key

    def read(self, key):
        if not re.fullmatch("[a-f0-9]{64}", key):
            raise ValueError("无效的文件指纹")
        data = bounded(self.base / key, 128 * 1024**2)
        if sha(data) != key:
            raise ValueError("缓存已损坏")
        return data

    def history(self, count=15):
        with closing(sqlite3.connect(self.db)) as db:
            return [(i, utc, status, json.loads(raw)) for i, utc, status, raw in db.execute(
                "SELECT id,utc,status,plan FROM history ORDER BY id DESC LIMIT ?", (count,))]

    def snapshot(self):
        with closing(sqlite3.connect(self.db)) as db:
            row = db.execute("SELECT id,status,plan FROM history WHERE status!='cancelled' ORDER BY id DESC LIMIT 1").fetchone()
        if not row:
            return 0, {}
        rev, status, raw = row
        if status != "applied":
            raise ValueError("上次写入中断，请先恢复")
        plan = json.loads(raw)
        if plan["game"] != self.game:
            raise ValueError("该目录已有其他游戏的部署记录")
        return rev, plan["after"]

    def prepare(self, action, start, after, warnings=(), *, preserve=None, repair=False):
        revision, before = start
        old, new = installed(before), installed(after)
        changes = []
        for name in sorted(set(old) | set(new)):
            a, b = old.get(name), new.get(name)
            if repair and b and current(target(self.root, name)) is None:
                a = None
            if a == b or (a and preserve and preserve(name)):
                continue
            if current(target(self.root, name)) != a:
                raise ValueError(f"检测到外部文件或手动改动，未覆盖：{name}")
            changes.append([name, a, b])
        plan = dict(game=self.game, action=action, base=revision, before=before,
                    after=after, changes=changes, warnings=list(warnings))
        ticket = fingerprint(plan)
        self.pending = {ticket: deepcopy(plan)}
        return dict(plan, revision=ticket)

    def undo(self):
        start = self.snapshot()
        if not start[0]:
            raise ValueError("没有可回滚的记录")
        with closing(sqlite3.connect(self.db)) as db:
            row = db.execute("SELECT plan FROM history WHERE id=?", (start[0],)).fetchone()
        previous = json.loads(row[0])
        reverse = [[n, b, a] for n, a, b in previous["changes"]]
        for name, expected, _ in reverse:
            if current(target(self.root, name)) != expected:
                raise ValueError("回滚目标已被外部修改：" + name)
        plan = dict(game=self.game, action="rollback", base=start[0], before=start[1],
                    after=previous["before"], changes=reverse, warnings=[])
        ticket = fingerprint(plan)
        self.pending = {ticket: deepcopy(plan)}
        return dict(plan, revision=ticket)

    def _write(self, name, expected, desired):
        path = target(self.root, name, create=desired is not None)
        if current(path) != expected:
            raise ValueError(f"文件已变化：{name}")
        if desired is None:
            path.unlink()
        else:
            data = self.read(desired)
            tmp = path.parent / (".ict-" + uuid4().hex)
            try:
                with tmp.open("xb") as out:
                    out.write(data)
                if current(target(self.root, name)) != expected:
                    raise ValueError("写入前文件已变化")
                if expected is None:
                    if os.name == "nt":
                        # Windows rename refuses an existing target, including on exFAT.
                        tmp.rename(path)
                    else:
                        os.link(tmp, path)
                else:
                    tmp.replace(path)
            finally:
                tmp.unlink(missing_ok=True)
        if current(path) != desired:
            raise ValueError("落盘核验失败")

    def _restore(self, plan):
        unresolved = []
        for name, old, new in reversed(plan["changes"]):
            actual = current(target(self.root, name))
            if actual == old:
                continue
            if actual != new:
                unresolved.append(name)
                continue
            self._write(name, new, old)
        if unresolved:
            raise ValueError("中断后文件又有变化，拒绝强制恢复：" + unresolved[0])

    def recover(self):
        with closing(sqlite3.connect(self.db)) as db, db:
            db.execute("BEGIN IMMEDIATE")
            row = db.execute("SELECT id,plan FROM history WHERE status='writing'").fetchone()
            if row:
                plan = json.loads(row[1])
                if plan["game"] != self.game:
                    raise ValueError("游戏不符")
                self._restore(plan)
                db.execute("UPDATE history SET status='cancelled' WHERE id=?", (row[0],))
                return True
        return False

    def apply(self, revision):
        plan = self.pending.pop(revision, None)
        if not plan or revision != fingerprint(plan):
            raise ValueError("必须重新预览并确认")
        with closing(sqlite3.connect(self.db)) as db:
            with db:
                db.execute("BEGIN IMMEDIATE")
                if self.snapshot() != (plan["base"], plan["before"]):
                    raise ValueError("部署状态已变化，请重新预览")
                for name, old, new in plan["changes"]:
                    if current(target(self.root, name)) != old:
                        raise ValueError("预览过期：" + name)
                    for key in (old, new):
                        if key:
                            self.read(key)
                seq = db.execute("INSERT INTO history(status,plan) VALUES('writing',?)",
                                 (json.dumps(plan, ensure_ascii=False),)).lastrowid
            with db:
                db.execute("BEGIN IMMEDIATE")
                if db.execute("SELECT status FROM history WHERE id=?", (seq,)).fetchone()[0] != "writing":
                    raise ValueError("任务已取消")
                try:
                    for change in plan["changes"]:
                        self._write(*change)
                except Exception:
                    self._restore(plan)
                    db.execute("UPDATE history SET status='cancelled' WHERE id=?", (seq,))
                    db.commit()
                    raise
                db.execute("UPDATE history SET status='applied' WHERE id=?", (seq,))
        return len(plan["changes"])
