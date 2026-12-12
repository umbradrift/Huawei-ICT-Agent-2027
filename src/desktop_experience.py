"""Confirmed UIA procedures in the existing long-term memory database.

A match supplies one non-authoritative hint, never a command or permission.
"""
from contextlib import closing
from dataclasses import asdict, dataclass
from datetime import date
from hashlib import sha256
import json
from math import fsum
from pathlib import Path
import re
import sqlite3
from uuid import uuid4

from .action_review import command_warnings, normalize
from .desktop_operator import DANGEROUS, LABELS, PRIVATE
from .memory_selection import Memory
from .memory_history import live, purge, reliability
from .memory_workflow import unit_vector

LEARNABLE = {"invoke", "toggle", "expand", "collapse", "select", "scroll_up", "scroll_down"}
SENSITIVE = re.compile(r"[/\\]|@|https?:|(?:\d[ -]?){7}|登录|授权码|口令|银行卡|pin码|token|secret", re.I)


@dataclass(frozen=True)
class App:
    name: str
    scope: str
    version: str


def digest(value):
    return sha256(json.dumps(value, ensure_ascii=False, sort_keys=True).encode()).hexdigest()


def screen(view):
    # Ignore ordering, coordinates, focus, runtime ids and non-interactive text.
    if view["private"] or view["limited"]:
        return ""
    keys = [(c["role"], c["name"], c["state"], c.get("feature", ""), sorted(c["actions"]))
            for c in view["controls"] if c["actions"] and c["role"] != "Edit"]
    return digest(sorted(keys)) if keys else ""


def safe_name(value):
    return (isinstance(value, str) and 0 < len(value.strip()) <= 80 and value.isprintable()
            and not PRIVATE.search(value) and not SENSITIVE.search(value)
            and not DANGEROUS.search(normalize(value)) and not command_warnings(value, web=True))


@dataclass(frozen=True)
class Step:
    action: str
    role: str
    name: str
    state: str
    feature: str
    before: str
    after: str

    def locate(self, view):
        if not self.before or screen(view) != self.before or self.action not in LEARNABLE or not safe_name(self.name):
            return None
        ids = [i for i, c in enumerate(view["controls"], 1)
               if (c["role"], c["name"], c["state"], c.get("feature", "")) ==
                  (self.role, self.name, self.state, self.feature) and self.action in c["actions"]]
        return ids[0] if len(ids) == 1 else None


@dataclass(frozen=True)
class Lesson:
    app: App
    goal: str
    note: str
    steps: tuple[Step, ...]
    memory_id: str = ""

    def memory(self):
        title = f"{date.today()} 桌面操作 · {self.app.name} {self.app.version} · {self.goal} · 已确认 {len(self.steps)} 步"
        lines = [f"用户在 {self.app.name}（文件版本 {self.app.version}）完成了「{self.goal}」。",
                 "助手逐步操作，用户已核对最终结果。以下为当时的界面线索，之后仍要重新观察并确认。"]
        for i, step in enumerate(self.steps, 1):
            state = f"（原状态 {step.state}）" if step.state else ""
            lines.append(f"{i}. {LABELS[step.action]} · {step.role} · {step.name}{state}")
        if self.note:
            lines.append("用户备注  " + self.note)
        return Memory(uuid4().hex, title, "\n".join(lines))

    def attach(self, db, memory_id):
        db.execute("""CREATE TABLE IF NOT EXISTS desktop_experiences (
            memory_id TEXT PRIMARY KEY REFERENCES memories(id) ON DELETE CASCADE,
            app TEXT NOT NULL, version TEXT NOT NULL, entry TEXT NOT NULL,
            goal TEXT NOT NULL, note TEXT NOT NULL, steps TEXT NOT NULL)""")
        db.execute("""CREATE INDEX IF NOT EXISTS desktop_lookup
                      ON desktop_experiences(app,version,entry)""")
        db.execute("INSERT INTO desktop_experiences VALUES (?,?,?,?,?,?,?)",
                   (memory_id, self.app.scope, self.app.version, self.steps[0].before, self.goal, self.note,
                    json.dumps([asdict(s) for s in self.steps], ensure_ascii=False)))


def exists(db):
    return db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='desktop_experiences'").fetchone()


def history(path, app):
    if not Path(path).is_file():
        return []
    with closing(sqlite3.connect(Path(path).resolve().as_uri()+"?mode=ro", uri=True)) as db:
        if not exists(db):
            return []
        return db.execute(f"""SELECT m.id,m.title,m.detail FROM desktop_experiences AS e
            JOIN memories AS m ON m.id=e.memory_id WHERE e.app=? AND {live(db, "m.id")} ORDER BY m.rowid DESC""", (app.scope,)).fetchall()


def forget(path, app, memory_id):
    with closing(sqlite3.connect(path)) as db, db:
        deleted = db.execute("DELETE FROM desktop_experiences WHERE memory_id=? AND app=?",
                             (memory_id, app.scope)).rowcount
        if deleted != 1:
            raise ValueError("这条经验不存在或不属于当前应用。")
        purge(db, memory_id)


def candidates(store, app, task, view):
    entry = screen(view)
    if not entry or not app.version:
        return []
    with closing(sqlite3.connect(store.path)) as db:
        if not exists(db):
            return []
        rows = db.execute(f"""SELECT m.title,m.vector,e.goal,e.note,e.steps,m.id
            FROM desktop_experiences AS e JOIN memories AS m ON m.id=e.memory_id
            WHERE e.app=? AND e.version=? AND e.entry=? AND m.embedding_model=? AND {live(db, "m.id")}
            ORDER BY m.rowid DESC""", (app.scope, app.version, entry, store.embedding_model)).fetchall()
        rates = {r[-1]: reliability(db, r[-1]) for r in rows}
    rows.sort(key=lambda r: -rates[r[-1]])
    result, seen = [], set()
    for title, encoded, goal, note, raw, key_id in rows:
        key = " ".join(goal.casefold().split())
        if key in seen:
            continue
        steps = tuple(Step(**item) for item in json.loads(raw))
        if not 1 <= len(steps) <= 12 or steps[0].locate(view) is None:
            continue
        seen.add(key)
        lesson = Lesson(app, goal, note, steps, key_id)
        if key == " ".join(task.casefold().split()):
            return [(title, lesson)]
        result.append((title, lesson, encoded, rates[key_id]))
    if not result:
        return []
    vector = unit_vector(store.embed(task))
    ranked = []
    for title, lesson, encoded, rate in result:
        score = fsum(a*b for a, b in zip(vector, json.loads(encoded), strict=True))
        if score >= 0.60:
            ranked.append((score + .15*(rate-.5), title, lesson))
    return [(t, lesson) for _, t, lesson in sorted(ranked, key=lambda row: -row[0])[:3]]


class Experience:
    """Ephemeral per-task observer. Only a separate user action can persist a lesson."""
    def __init__(self, app, store=None):
        self.app = app
        self.store = store
        self.options = []
        self.active = None
        self.index = 0
        self.records = []
        self.reason = "" if app.version else "未取得可靠文件版本，本次不学习。"
        self.finished = False
        self.used_id = ""
        self.run_id = uuid4().hex

    def offer(self, task, view, log):
        if self.store is None or self.reason:
            return
        try:
            self.options = candidates(self.store, self.app, task, view)
        except (OSError, ValueError, TypeError, KeyError, sqlite3.Error, ArithmeticError):
            log("经验检索不可用，改用实时界面。")
            return
        if not self.options:
            log("没有匹配当前版本和起始界面的经验，按实时界面规划。")
        elif self.options[0][1].goal.casefold().split() == task.casefold().split():
            self.choose(1, log)

    def choose(self, number, log):
        if type(number) is int and 1 <= number <= len(self.options):
            self.active = self.options[number-1][1]
            log("已匹配历史经验。仍需逐步核对和确认。")
        else:
            log("未选中有效经验，按实时界面规划。")
        self.options = []

    def drop(self, log):
        if self.active:
            log("当前操作或界面偏离经验，停止沿用旧路径。")
        self.active = None
        self.options = []

    def enrich(self, payload, view, log):
        if self.options:
            payload["experience_titles"] = [{"id": i, "title": title}
                                             for i, (title, _) in enumerate(self.options, 1)]
        if self.active:
            step = self.active.steps[self.index]
            number = step.locate(view)
            if not number:
                self.drop(log)
                return
            self.used_id = self.active.memory_id
            payload["experience_hint"] = dict(action=step.action, id=number, note=self.active.note,
                                              step=self.index+1, total=len(self.active.steps))

    def observe(self, op, target, before, after, log):
        self.options = []
        if self.reason:
            return
        old, new = screen(before), screen(after)
        if (op not in LEARNABLE or not target or not safe_name(target["name"])
                or not old or not new or old == new):
            self.reason = "包含不宜复用的动作、敏感界面、未完整读取或无法核对变化的步骤。"
        else:
            step = Step(op, target["role"], target["name"], target["state"],
                        target.get("feature", ""), old, new)
            if step.locate(before) is None or (self.records and self.records[-1].after != old):
                self.reason = "控件不唯一或操作路径不连续。"
        if self.reason:
            self.records.clear()
            self.drop(log)
            return
        self.records.append(step)
        if self.active:
            if self.active.steps[self.index] != step:
                self.drop(log)
            else:
                self.index += 1
                if self.index == len(self.active.steps):
                    self.active = None
                    log("历史步骤已走完，需核对实际结果。")

    def lesson(self, goal, note):
        if not self.finished or self.reason or not self.records:
            raise ValueError(self.reason or "没有可确认的完整操作路径。")
        if not 1 <= len(goal.strip()) <= 100 or len(note) > 200 or not (goal+note).isprintable():
            raise ValueError("请填写单行目标（最多 100 字）和可选单行备注（最多 200 字）。")
        if PRIVATE.search(goal+note) or SENSITIVE.search(goal+note) or command_warnings(goal+note):
            raise ValueError("请移除敏感信息、路径、命令或链接后再保存。")
        return Lesson(self.app, goal.strip(), note.strip(), tuple(self.records))
