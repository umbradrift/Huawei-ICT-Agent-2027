"""Durable reminders. A rule grants observation of one local signal, never execution of arbitrary content."""
from contextlib import closing, contextmanager
from hashlib import sha256
import os
import re
import sqlite3
import time

from ..disk_space import root_path

LABELS = {"time":"到点或定期","folder":"目录变化","start":"应用启动","exit":"应用退出",
          "memory":"内存占用达到百分比","disk":"目录所在盘剩余 GiB 不足"}
ACTIONS = ("提醒","创建待核对任务","采样 CPU 与内存")


def observe(kind,target):
    import psutil
    if kind=="folder":
        root = root_path(target)
        rows = []
        with os.scandir(root) as entries:
            for entry in entries:
                if len(rows)>=3000:
                    raise ValueError("请缩小到 3000 项以内的目录。")
                stat = entry.stat(follow_symlinks=False)
                rows.append((entry.name,stat.st_size,stat.st_mtime_ns,stat.st_dev,stat.st_ino))
        return sha256(repr(sorted(rows)).encode()).hexdigest()
    if kind in ("start","exit"):
        return str(int(any((p.info.get("name") or "").casefold()==target.casefold()
                           for p in psutil.process_iter(["name"]))))
    if kind=="memory":
        return str(int(psutil.virtual_memory().percent>=int(target)))
    if kind=="disk":
        path,amount = target.rsplit("|",1)
        return str(int(psutil.disk_usage(str(root_path(path))).free<int(amount)*2**30))
    return ""


class Rules:
    def __init__(self,path):
        self.path = path
        with self.db() as db:
            db.executescript("""CREATE TABLE IF NOT EXISTS rules(
                id INTEGER PRIMARY KEY, kind TEXT, target TEXT, label TEXT, action TEXT, due INTEGER,
                period INTEGER, last TEXT, enabled INTEGER, rev INTEGER DEFAULT 0);
                CREATE TABLE IF NOT EXISTS quiet_hours(
                id INTEGER PRIMARY KEY CHECK(id=1), start INTEGER, stop INTEGER);
                CREATE TABLE IF NOT EXISTS alerts(id INTEGER PRIMARY KEY, rule INTEGER,
                stamp INTEGER, label TEXT, action TEXT, seen INTEGER DEFAULT 0);""")

    @contextmanager
    def db(self):
        with closing(sqlite3.connect(self.path)) as db, db:
            db.row_factory = sqlite3.Row
            yield db

    def add(self,kind,target,label,action,due,period=0,*,confirmed=False):
        if (confirmed is not True or kind not in LABELS or action not in ACTIONS or not label.strip()
                or len(label)>300 or not label.isprintable() or type(due)!=int or due<=0
                or type(period)!=int or period and (kind!="time" or not 60<=period<=366*86400)):
            raise ValueError("请核对名称、条件与时间，周期最短一分钟。")
        if kind in ("start","exit") and not re.fullmatch(r"[\w. -]{1,100}\.exe",target,re.I):
            raise ValueError("仅填写进程名，例如 notepad.exe。")
        if kind in ("memory","disk") and not 1<=int(target.split("|")[-1])<=100:
            raise ValueError("阈值限 1–100。")
        last = observe(kind,target)
        with self.db() as db:
            if db.execute("SELECT COUNT(*) FROM rules").fetchone()[0]>=100:
                raise ValueError("最多保存 100 条，请先移除旧规则。")
            return db.execute("INSERT INTO rules(kind,target,label,action,due,period,last,enabled) VALUES(?,?,?,?,?,?,?,1)",
                              (kind,target,label,action,due,period,last)).lastrowid

    def rows(self):
        with self.db() as db:
            return [dict(r) for r in db.execute("SELECT * FROM rules ORDER BY id DESC")]

    def change(self,row,remove=False):
        with self.db() as db:
            sql = "DELETE FROM rules" if remove else "UPDATE rules SET enabled=1-enabled,rev=rev+1"
            if not db.execute(sql+" WHERE id=? AND rev=?",(row["id"],row["rev"])).rowcount:
                raise ValueError("规则已变化，请刷新。")
            if remove:
                db.execute("DELETE FROM alerts WHERE rule=?",(row["id"],))

    def tick(self,now=None):
        now = int(time.time()) if now is None else now
        for r in self.rows():
            if not r["enabled"] or now<r["due"]:
                continue
            kind = r["kind"]
            label,action = r["label"],r["action"]
            try:
                last = observe(kind,r["target"])
                fire = kind=="time" or (last!=r["last"] and
                       (kind=="folder" or last==("0" if kind=="exit" else "1")))
                if not fire and last==r["last"]:
                    continue
                due,period = r["due"],r["period"]
                enabled = int(kind!="time" or period>0)
                if period:
                    due += ((now-due)//period+1)*period
                if fire and action==ACTIONS[2]:
                    import psutil
                    label += f" · CPU {psutil.cpu_percent(.2)}% · 内存 {psutil.virtual_memory().percent}%"
            except Exception as exc:
                enabled,fire,due,last = 0,True,r["due"],r["last"]
                label,action = f"规则 #{r['id']} 已暂停，请检查目标（{type(exc).__name__}）",ACTIONS[0]
            with self.db() as db:
                updated = db.execute("UPDATE rules SET enabled=?,last=?,due=?,rev=rev+1 WHERE id=? AND rev=? AND enabled=1",
                                     (enabled,last,due,r["id"],r["rev"]))
                if updated.rowcount and fire:
                    if kind=="folder":
                        # Keep the snooze deadline and replace pending folder notifications atomically.
                        existing = db.execute("SELECT id FROM alerts WHERE rule=? AND seen=0 ORDER BY id DESC LIMIT 1",
                                              (r["id"],)).fetchone()
                        if existing:
                            db.execute("UPDATE alerts SET stamp=max(stamp,?),label=?,action=? WHERE id=?",
                                       (now,label,action,existing[0]))
                            continue
                    db.execute("INSERT INTO alerts(rule,stamp,label,action) VALUES(?,?,?,?)",(r["id"],now,label,action))
                    db.execute("DELETE FROM alerts WHERE seen=1 AND id NOT IN (SELECT id FROM alerts ORDER BY id DESC LIMIT 500)")

    def alerts(self,now=None):
        now = int(time.time()) if now is None else now
        with self.db() as db:
            return [dict(r) for r in db.execute(
                "SELECT * FROM alerts WHERE seen=0 AND stamp<=? ORDER BY stamp,id LIMIT 200",(now,))]

    def snooze(self,row,minutes,now=None):
        now = int(time.time()) if now is None else now
        if type(minutes)!=int or not 1<=minutes<=10080:
            raise ValueError("稍后提醒限 1 分钟至 7 天。")
        with self.db() as db:
            if not db.execute("""UPDATE alerts SET stamp=? WHERE id=? AND stamp=? AND seen=0
                                AND stamp<=? AND rule=? AND label=?""",
                              (now+minutes*60,row["id"],row["stamp"],now,row["rule"],row["label"])).rowcount:
                raise ValueError("提醒已变化，请重新打开。")

    def quiet(self):
        with self.db() as db:
            row = db.execute("SELECT start,stop FROM quiet_hours WHERE id=1").fetchone()
            return tuple(row) if row else (0,0)

    def set_quiet(self,start,stop):
        if any(type(n)!=int or not 0<=n<1440 for n in (start,stop)):
            raise ValueError("时间超出范围。")
        with self.db() as db:
            db.execute("INSERT OR REPLACE INTO quiet_hours VALUES(1,?,?)",(start,stop))

    def muted(self,minute):
        start,stop = self.quiet()
        return start<=minute<stop if start<=stop else minute>=start or minute<stop

    def accept(self,key,stamp=None):
        with self.db() as db:
            if not db.execute("UPDATE alerts SET seen=1 WHERE id=? AND seen=0 AND (? IS NULL OR stamp=?)",
                              (key,stamp,stamp)).rowcount:
                raise ValueError("提醒已处理或已移除。")
