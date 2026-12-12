"""Local, explicitly saved records. Revision checked deletions; no credentials or executable code."""
from contextlib import closing
from datetime import datetime, timezone
import json
import sqlite3


class Records:
    def __init__(self, path):
        self.path = path
        with closing(sqlite3.connect(path)) as db, db:
            db.execute("""CREATE TABLE IF NOT EXISTS companion(
                id INTEGER PRIMARY KEY AUTOINCREMENT, kind TEXT, scope TEXT,
                stamp TEXT, title TEXT, data TEXT)""")

    def add(self, kind, scope, title, data, *, confirmed=False, replace=False):
        if confirmed is not True or not title.strip() or len(title)>160 or not title.isprintable():
            raise ValueError("请核对本机记录和名称。")
        body = json.dumps(data, ensure_ascii=False, allow_nan=False)
        if len(body)>2_000_000:
            raise ValueError("记录太大，请缩小范围。")
        with closing(sqlite3.connect(self.path)) as db, db:
            db.execute("BEGIN IMMEDIATE")
            if replace:
                db.execute("DELETE FROM companion WHERE kind=? AND scope=?", (kind,scope))
            if db.execute("SELECT count(*) FROM companion WHERE kind=? AND scope=?", (kind,scope)).fetchone()[0]>=100:
                raise ValueError("同一范围最多 100 条，请先移除旧记录。")
            return db.execute("INSERT INTO companion(kind,scope,stamp,title,data) VALUES(?,?,?,?,?)",
                              (kind,scope,datetime.now(timezone.utc).isoformat(timespec="seconds"),
                               title,body)).lastrowid

    def rows(self, kind, scope):
        with closing(sqlite3.connect(self.path)) as db:
            return db.execute("SELECT id,stamp,title FROM companion WHERE kind=? AND scope=? ORDER BY id DESC",
                              (kind,scope)).fetchall()

    def get(self, kind, scope, key):
        with closing(sqlite3.connect(self.path)) as db:
            row = db.execute("SELECT data FROM companion WHERE kind=? AND scope=? AND id=?",
                             (kind,scope,key)).fetchone()
        if not row:
            raise ValueError("记录已移除或不属于此范围。")
        return json.loads(row[0])

    def remove(self, kind, scope, key):
        with closing(sqlite3.connect(self.path)) as db, db:
            db.execute("PRAGMA secure_delete=ON")
            if not db.execute("DELETE FROM companion WHERE kind=? AND scope=? AND id=?",
                              (kind,scope,key)).rowcount:
                raise ValueError("记录不存在。")
