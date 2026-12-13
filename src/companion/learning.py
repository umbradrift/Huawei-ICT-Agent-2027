"""Guided local demonstrations. Observe only explicit before/after UIA snapshots."""
from tkinter import messagebox, simpledialog

from ..assistant.panel import select_one, confirm
from ..desktop_experience import Experience, LEARNABLE, safe_name, screen
from ..desktop_operator import LABELS
from ..experience_panel import confirm_lesson
from ..windows_operator import Operator, app_identity
from .records import Records


def choices(view):
    if not screen(view):
        raise ValueError("界面敏感、控件不完整或无可识别的动作。")
    return [(op,c) for c in view["controls"] if c["role"]!="Edit" and safe_name(c["name"])
            for op in c["actions"] if op in LEARNABLE]


def record(trail, action, before, after):
    if len(trail.records)>=12:
        raise ValueError("一次最多示范 12 步。")
    attempt = Experience(trail.app)
    attempt.records = trail.records.copy()
    attempt.observe(*action,before,after,lambda _:None)
    if attempt.reason:
        raise ValueError(attempt.reason)
    attempt.finished = True
    return attempt


class Learning:
    def __init__(self, panel):
        self.p = panel
        self.trail = self.draft = None

    def check(self):
        p = self.p
        if p.running or p.service.busy or not p.app or not p.app.version or app_identity(p.target)!=p.app:
            raise ValueError("请等操作结束，并绑定能识别版本的同一个普通窗口。")
        return p.app

    def guard(self, action):
        try:
            self.check()
            action()
        except Exception as exc:
            self.p.status.set(str(exc))

    def read(self, callback, baseline=None):
        p = self.p
        app = self.check()
        p.running = True
        p.stop.clear()
        p.status.set("请切回目标窗口，F8 停止。" if baseline is None else "请切回目标窗口并亲自完成选定的一步。")

        def work():
            try:
                adapter = Operator(p.target,p.stop.is_set,p.events.put)
                adapter.resume()
                for _ in range(16 if baseline else 1):
                    adapter.wait(.5)
                    current = adapter.observe()
                    if app_identity(p.target)!=app or not screen(current):
                        raise ValueError("窗口或版本变化、存在敏感项或未完整读取。")
                    if baseline is None or screen(current)!=screen(baseline):
                        return current
                raise ValueError("未观察到控件状态变化，请从本步重新开始。")
            except Exception as exc:
                return str(exc)

        def done(value):
            p.running = False
            if not p.window.winfo_exists() or p.stop.is_set():
                return
            if isinstance(value,str):
                p.status.set(value)
            else:
                self.guard(lambda: callback(value))
        p.service.submit(work,done)

    def begin(self):
        if messagebox.askyesno("示范一步","仅在本机读取绑定窗口的控件名称与状态。请先切回目标窗口，"
                               "等读完后回助手选择动作，再亲自操作。请避开敏感信息。",parent=self.p.window,default="no"):
            self.read(self.choose)

    def choose(self, view):
        p = self.p
        p.status.set("请选择准备亲自执行的操作。")
        options = choices(view)
        n = select_one(p.window,"示范一步 · 选好后切回目标窗口，约 8 秒内完成",
                       [f"{LABELS[op]} · {c['role']} · {c['name']} {c['state']}" for op,c in options])
        if n is None:
            return
        op,c = options[n]

        def finish(after):
            trail = record(self.trail or Experience(p.app),(op,c),view,after)
            if messagebox.askyesno("核对示范",f"刚才只完成了「{LABELS[op]} · {c['name']}」且变化符合预期？",
                                   parent=p.window,default="no"):
                self.trail = trail
                p.log(f"示范 {len(trail.records)} · {LABELS[op]} · {c['name']}")
                p.status.set("可继续下一步或保存示范。重新绑定将清空未保存的示范。")
        self.read(finish,view)

    def save(self):
        if not self.trail:
            raise ValueError("尚未确认示范步骤。")
        p = self.p
        confirm_lesson(p.window,p.service,self.trail,p.goal.get("1.0","end").strip())

    def db(self):
        return Records(self.p.service.library.path.parent/"companion.sqlite3")

    def receive(self, app, query, text):
        p = self.p
        if not p.window.winfo_exists() or p.app!=app or p.learning is not self:
            return
        p.log("临时手册 · 请比对本机版本，按需逐步试用\n"+text)
        self.draft = (f"{app.name} {app.version}\n{query}\n{text}"
                      if app and app.version and "\nhttps://" in text else None)

    def keep(self):
        if not self.draft:
            raise ValueError("请通过本机引导或查软件教程生成临时手册。")
        app = self.p.app
        note = simpledialog.askstring("核对试用结果","亲自试用成功后，写下已验证的操作，避免私密内容。",
                                      parent=self.p.window)
        if not note:
            return
        if not 1<=len(note.strip())<=160 or not note.isprintable():
            raise ValueError("请提供 1–160 字的单行说明。")
        text = self.draft+"\n\n用户验证的操作\n"+note
        if confirm(self.p.window,"确认只保存到本机当前软件版本",text):
            self.check()
            self.db().add("handbook",app.scope,app.version[:80],dict(version=app.version,text=text),confirmed=True)
            self.p.log("已保存本版本手册。")

    def manuals(self):
        app, db = self.p.app,self.db()
        rows = db.rows("handbook",app.scope)
        n = select_one(self.p.window,"本机手册",[f"{stamp} · {version}" for _,stamp,version in rows])
        if n is not None:
            key = rows[n][0]
            data = db.get("handbook",app.scope,key)
            if data["version"]==app.version:
                self.p.log(data["text"])
            else:
                self.p.log("软件版本不同，请重新查阅并试用。")
            if messagebox.askyesno("管理手册","移除此条本机手册？",default="no",parent=self.p.window):
                db.remove("handbook",app.scope,key)
