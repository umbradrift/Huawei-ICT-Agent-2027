"""No paths, command lines, raw hardware identifiers or environment contents in snapshots."""
from contextlib import closing
import json
import sqlite3

from ..software_inventory import inventory
from ..windows_diagnostics import probe
from .diagnose import associations, driver_items, os_build, power_settings, startup_items
from .report import Entry, Report, changes

SCOPES = ("系统版本", "电源方案", "默认应用", "启动登记", "软件", "驱动")


def apps():
    rows, skipped = inventory()
    for app in rows:
        yield Entry("软件", app.key, app.name, f"{app.version or '版本未知'} · {app.publisher} · {app.scope}")
    if skipped:
        raise ValueError("软件清单不完整")


def capture(check, reader=probe):
    report = Report()
    for group, fn in zip(SCOPES, (lambda: os_build(reader), power_settings, associations, startup_items,
                                  apps, lambda: driver_items(reader)), strict=True):
        check()
        report.collect(group, fn)
    check()
    return report


class Snapshots:
    def __init__(self, path):
        self.path = path
        with closing(sqlite3.connect(path)) as db, db:
            db.execute("""CREATE TABLE IF NOT EXISTS snapshots(
                id INTEGER PRIMARY KEY AUTOINCREMENT, stamp TEXT DEFAULT CURRENT_TIMESTAMP,
                label TEXT, scopes TEXT, data TEXT)""")

    def save(self, label, report):
        label = label.strip()
        if not label.isprintable() or not 1 <= len(label) <= 60:
            raise ValueError("请输入 1 至 60 字的快照名称。")
        state = report.state()
        if not state or not set(state).issubset(SCOPES) or not any(state.values()):
            raise ValueError("未取得可保存的系统状态。")
        payload = json.dumps(state, ensure_ascii=False)
        if len(payload) > 4000000:
            raise ValueError("快照太大。")
        with closing(sqlite3.connect(self.path)) as db, db:
            db.execute("BEGIN IMMEDIATE")
            if db.execute("SELECT COUNT(*) FROM snapshots").fetchone()[0] >= 30:
                raise ValueError("已保存 30 份，请先移除不需要的快照。")
            return db.execute("INSERT INTO snapshots(label,scopes,data) VALUES(?,?,?)",
                              (label, "、".join(sorted(state)), payload)).lastrowid

    def history(self):
        with closing(sqlite3.connect(self.path)) as db:
            return db.execute("SELECT id,stamp,label,scopes FROM snapshots ORDER BY id DESC").fetchall()

    def read(self, key):
        with closing(sqlite3.connect(self.path)) as db:
            row = db.execute("SELECT data FROM snapshots WHERE id=?", (key,)).fetchone()
        if not row:
            raise ValueError("快照不存在，请刷新。")
        return json.loads(row[0])

    def compare(self, first, second):
        if first == second:
            raise ValueError("请选择两份不同快照。")
        return changes(self.read(first), self.read(second))

    def remove(self, key):
        with closing(sqlite3.connect(self.path)) as db, db:
            db.execute("PRAGMA secure_delete=ON")
            if not db.execute("DELETE FROM snapshots WHERE id=?", (key,)).rowcount:
                raise ValueError("快照不存在，请刷新。")
