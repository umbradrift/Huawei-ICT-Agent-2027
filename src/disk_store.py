"""Local space history and user-only, journaled quarantine operations."""
from collections import Counter
from contextlib import closing
from dataclasses import asdict, dataclass, replace
import json
import os
from pathlib import Path
import re
import shutil
import sqlite3
from .memory_history import live
import stat
import time
from uuid import uuid4

from .disk_space import DAY, HOLD, Item, checked, classify, hash_item, root_path
from .file_agent import _checked_path, _identity
from .file_changes import check_empty, move
from .file_insights import MIB, read_checked
from .folder_draft import _relative


@dataclass(frozen=True)
class Receipt:
    key: str
    item: Item
    digest: str
    backup: str
    at: float

    def held(self):
        name = Path(self.item.relative).with_name(HOLD + self.key + ".hold")
        return replace(self.item, relative=name.as_posix())


def verified_copy(path, digest):
    parent = root_path(path.parent)
    info = _checked_path(parent, path)
    if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1:
        raise ValueError("保留副本不可用")
    if read_checked(parent, path, info, info.st_size, digest=True) != digest:
        raise ValueError("保留副本内容已变化")


def protect_memory(report, memory_path):
    """Local exact path/name matching only. Never expose memory text to the disk agent."""
    if not memory_path.is_file():
        return 0
    candidates = list(report.candidates)
    names = {Path(i.relative).name.casefold() for i in report.largest + candidates}
    matches = set()
    with closing(sqlite3.connect(memory_path.resolve().as_uri()+"?mode=ro", uri=True)) as db:
        for title, detail in db.execute(f"SELECT title,detail FROM memories WHERE {live(db)}"):
            text = (title + "\n" + detail).casefold()
            matches.update(n for n in names - matches if n in text)
            if matches == names:
                break
    def linked(item):
        return Path(item.relative).name.casefold() in matches
    report.candidates = [i for i in candidates if not linked(i)]
    report.largest = [replace(i, kind="protected") if linked(i) else i for i in report.largest]
    protected = len(candidates)-len(report.candidates)
    if protected:
        report.skipped["长期记忆提到同名文件，已保护"] += protected
    return protected


class SpaceStore:
    def __init__(self, database):
        self.path = database
        with closing(sqlite3.connect(database)) as db, db:
            db.executescript("""
                CREATE TABLE IF NOT EXISTS samples(
                  scope TEXT, stamp REAL, total INTEGER, free INTEGER, logical INTEGER,
                  buckets TEXT, partial INTEGER);
                CREATE INDEX IF NOT EXISTS recency ON samples(scope,stamp);
                CREATE TABLE IF NOT EXISTS holds(
                  id TEXT PRIMARY KEY, scope TEXT, payload TEXT, status TEXT);
            """)

    @staticmethod
    def scope(report):
        return json.dumps([os.path.normcase(str(report.root)), report.root_id])

    def record(self, report):
        if report.truncated:
            return
        scope = self.scope(report)
        with closing(sqlite3.connect(self.path)) as db, db:
            previous = db.execute("""SELECT stamp,free,logical,buckets,partial FROM samples
                WHERE scope=? AND total=? ORDER BY stamp DESC LIMIT 1""", (scope, report.total)).fetchone()
            partial = any(key in report.skipped for key in ("不可访问", "目录不可读"))
            if previous:
                stamp, free, logical, buckets, incomplete = previous
                delta = report.folders - Counter(json.loads(buckets))
                report.trend = dict(since=stamp, growth=report.logical-logical, free_change=report.free-free,
                                    increases=delta.most_common(12), partial=bool(partial or incomplete))
            db.execute("INSERT INTO samples VALUES (?,?,?,?,?,?,?)",
                       (scope, report.at, report.total, report.free, report.logical,
                        json.dumps(report.folders), partial))
            db.execute("""DELETE FROM samples WHERE scope=? AND rowid NOT IN
                       (SELECT rowid FROM samples WHERE scope=? ORDER BY stamp DESC LIMIT 60)""", (scope, scope))
            rows = db.execute("""SELECT stamp,free FROM samples WHERE scope=? AND total=?
                AND stamp>=? ORDER BY stamp""", (scope, report.total, report.at-30*DAY)).fetchall()
            if len(rows) >= 3 and report.at-rows[0][0] >= 2*DAY and rows[0][1] > report.free:
                daily = (rows[0][1]-report.free)*DAY/(report.at-rows[0][0])
                report.trend.update(days_left=report.free/daily, daily=daily, samples=len(rows))

    def _status(self, key, state):
        with closing(sqlite3.connect(self.path)) as db, db:
            db.execute("UPDATE holds SET status=? WHERE id=?", (state, key))

    def held(self, report):
        result = []
        with closing(sqlite3.connect(self.path)) as db:
            rows = db.execute("""SELECT id, payload, status FROM holds WHERE scope=?
                AND status IN ('moving','held','restoring','purging') ORDER BY rowid DESC""",
                              (self.scope(report),)).fetchall()
        for key, raw, state in rows:
            data = json.loads(raw)
            item = data["item"]
            item["identity"] = tuple(item["identity"])
            if (not re.fullmatch("[0-9a-f]{32}", key) or data["key"] != key
                    or _relative(item["relative"]) != item["relative"]):
                raise ValueError("暂存记录无效")
            data["item"] = Item(**item)
            row = Receipt(**data)
            if state != "held" and not os.path.lexists(report.root / row.held().relative):
                # Unknown outcomes stay in the journal. Never retry a removal blindly.
                continue
            result.append(row)
        return result

    @staticmethod
    def _root(report):
        if root_path(report.root) != report.root or _identity(report.root.stat())[:2] != report.root_id:
            raise ValueError("扫描目录已变化，请重新扫描")

    def stage(self, report, item, *, destination=None):
        self._root(report)
        if (item not in (report.candidates if destination is None else report.largest)
                or _relative(item.relative) != item.relative):
            raise ValueError("请选择本轮扫描中允许处理的文件")
        source, info = checked(report.root, item)
        current = classify(source, info, time.time())
        digest = hash_item(report.root, item)
        backup = ""
        if destination is not None:
            if item.kind not in {"archive", "media"} or item.kind != current:
                raise ValueError("仅支持迁出视频和压缩包")
            dest = root_path(destination)
            if dest.stat().st_dev == info.st_dev:
                raise ValueError("目标应为另一块卷，同卷移动不能释放空间")
            check_empty(dest, source.name)
            if shutil.disk_usage(dest).free < item.length:
                raise ValueError("目标盘空间不足")
            target = dest / source.name
            if os.name == "nt":
                import ctypes as ct
                copy = ct.WinDLL("kernel32", use_last_error=True).CopyFileW
                copy.argtypes = [ct.c_wchar_p, ct.c_wchar_p, ct.c_int]
                copy.restype = ct.c_int
                if not copy(str(source), str(target), 1):
                    raise ct.WinError(ct.get_last_error())
            else:
                with source.open("rb") as src, target.open("xb") as out:
                    if _identity(os.fstat(src.fileno())) != item.identity:
                        raise ValueError("复制源变化")
                    shutil.copyfileobj(src, out, MIB)
                    out.flush()
                    os.fsync(out.fileno())
            verified_copy(target, digest)
            backup = str(target)
        elif item.kind == "duplicate" and current == "archive" and item.keeper:
            keeper = report.root / _relative(item.keeper)
            verified_copy(keeper, digest)
            if source.samefile(keeper):
                raise ValueError("不能移走唯一副本")
        elif current not in ("temp", "cache") or item.kind != current:
            raise ValueError("不允许清理该类型")
        row = Receipt(uuid4().hex, item, digest, backup, time.time())
        checked(report.root, item)
        with closing(sqlite3.connect(self.path)) as db, db:
            db.execute("INSERT INTO holds VALUES (?,?,?,?)", (
                row.key, self.scope(report), json.dumps(asdict(row)), "moving"))
        move(report.root, item.relative, row.held().relative, list(item.identity))
        self._status(row.key, "held")
        return row

    def finish(self, report, rows, *, purge=False):
        """Only the desktop confirmation path calls this with purge=True."""
        self._root(report)
        active = {r.key: r for r in self.held(report)}
        if not rows or len({r.key for r in rows}) != len(rows):
            raise ValueError("请选择不同的暂存记录")
        for row in rows:
            if active.get(row.key) != row:
                raise ValueError("暂存记录已经改变")
            item = row.item
            checked(report.root, row.held())
            if purge:
                if row.backup:
                    if not Path(row.backup).is_file():
                        raise ValueError("迁移副本不在线，不能清除原件")
                elif item.kind == "duplicate" and item.keeper:
                    if not (report.root / _relative(item.keeper)).is_file():
                        raise ValueError("保留副本缺失，请先恢复")
                elif item.kind not in {"temp", "cache"}:
                    raise ValueError("缺少可核验的保留副本")
            else:
                check_empty(report.root, item.relative)
        before = shutil.disk_usage(report.root).free
        completed = 0
        try:
            for row in rows:
                path, _ = checked(report.root, row.held())
                if hash_item(report.root, row.held()) != row.digest:
                    raise ValueError("暂存内容已变化，保留文件")
                if purge:
                    self._status(row.key, "purging")
                    if row.backup or row.item.keeper:
                        copy = Path(row.backup) if row.backup else report.root / _relative(row.item.keeper)
                        verified_copy(copy, row.digest)
                        if copy.samefile(path):
                            raise ValueError("没有独立副本")
                    checked(report.root, row.held())
                    path.unlink()
                    self._status(row.key, "purged")
                else:
                    self._status(row.key, "restoring")
                    move(report.root, row.held().relative, row.item.relative, list(row.item.identity))
                    self._status(row.key, "restored")
                completed += 1
        except (OSError, ValueError, sqlite3.Error) as exc:
            raise ValueError(f"已完成 {completed} 项后停止。请刷新暂存记录。{exc}") from exc
        return completed, shutil.disk_usage(report.root).free - before
