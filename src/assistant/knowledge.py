"""Local review of proposed corrections, preferences, procedures and failure lessons."""
from contextlib import closing
from datetime import datetime
import json
import sqlite3
import tkinter as tk
from tkinter import messagebox, simpledialog, ttk
from uuid import uuid4

from .. import memory_history as memory
from ..desktop_forms import Form
from ..screenshot_assistant import Endpoint, configured_memory


class Knowledge:
    def __init__(self, owner, services, session=None, refresh=None):
        self.services, self.session, self.refresh = services, session, refresh
        self.path = services.memory_path
        self.vote = uuid4().hex
        w = self.window = tk.Toplevel(owner)
        w.title("记忆与经验")
        w.geometry("880x600")
        bar = ttk.Frame(w, padding=8)
        bar.pack(fill="x")
        self.query = ttk.Entry(bar)
        self.query.pack(side="left", fill="x", expand=True)
        self.query.bind("<Return>", lambda _: self.run(self.reload))
        self.old = tk.BooleanVar(value=False)
        ttk.Checkbutton(bar, text="含失效版本", variable=self.old, command=self.reload).pack(side="left")
        self.button(bar, "搜索", self.reload)
        if session:
            self.button(bar, "与任务相关", self.related)
        self.seen = set()
        self.lookup = None
        self.button(bar, "下一批", lambda: self.related(True))
        self.button(bar, "关联追查", self.follow)
        self.button(bar, "相似与冲突", self.audit)
        self.list = tk.Listbox(w, height=13, selectmode="extended", exportselection=False)
        self.list.pack(fill="both", expand=True, padx=10)
        self.list.bind("<<ListboxSelect>>", lambda _: self.inspect())
        self.detail = tk.Text(w, height=10, wrap="word", state="disabled")
        self.detail.pack(fill="both", expand=True, padx=10, pady=6)
        actions = ttk.Frame(w, padding=5)
        actions.pack(fill="x")
        for title, fn in [("新建", self.write), ("修正或合并", self.edit), ("失效", self.invalidate),
                          ("删除", self.delete), ("有效", lambda: self.rate(True)),
                          ("无效", lambda: self.rate(False))]:
            self.button(actions, title, fn)
        if session:
            row = ttk.Frame(w, padding=5)
            row.pack(fill="x")
            for title, fn in [("引用所选记忆", self.link), ("清空引用", lambda: self.link(True)),
                              ("复用工具顺序", self.reuse), ("保存本次经验", self.learn),
                              ("偏好候选", self.preferences)]:
                self.button(row, title, fn)
        self.reload()

    def run(self, fn):
        try:
            fn()
        except (ValueError, OSError, sqlite3.Error, KeyError, TypeError) as exc:
            messagebox.showwarning("记忆", str(exc), parent=self.window)

    def button(self, bar, title, fn):
        ttk.Button(bar, text=title, command=lambda: self.run(fn)).pack(side="left", padx=3)

    def display(self, rows):
        self.rows = rows
        self.list.delete(0, "end")
        for row in rows:
            label = "已替换" if row["state"] == "superseded" else "已失效" if row["state"] != "active" else ""
            self.list.insert("end", f"{label}  {memory.KINDS[row['kind']]}  ·  {row['title']}")
        if rows:
            self.list.selection_set(0)
        self.inspect()

    def reload(self):
        self.lookup = None
        if hasattr(self,"index"):
            del self.index
        from .recall import scope_terms,tags
        required,query = scope_terms(self.query.get())
        query = memory.normalize(query)
        self.display([r for r in memory.entries(self.path, self.old.get())
                      if (not required or required<=tags(r)) and query in memory.normalize(r["title"]+r["detail"]+r["topic"])])

    def related(self, more=False):
        from .recall import Index
        query = self.query.get().strip() or (self.session.s["goal"] if self.session else "")
        if not more or not self.lookup or self.lookup[0] != query:
            self.seen.clear()
            self.lookup = (query, None)
        if not more or not hasattr(self,"index"):
            self.index = Index(self.path)
        rows = self.index.search(query, seen=self.seen, anchor=self.lookup[1])
        self.seen.update(r["id"] for r in rows)
        self.display(rows)

    def follow(self):
        row, = self.selected(True)
        self.seen = {row["id"]}
        self.lookup = (self.query.get().strip() or (self.session.s["goal"] if self.session else ""),row["id"])
        self.related(True)

    def audit(self):
        from .recall import similar
        rows = {r["id"]:r for r in memory.entries(self.path)}
        pairs = similar(self.path)
        self.display([{**rows[k],"reason":reason+" · 对照 "+rows[other]["title"]}
                      for reason,a,b in pairs for k,other in ((a,b),(b,a)) if k in rows and other in rows])

    def selected(self, one=False, active=True):
        rows = [self.rows[i] for i in self.list.curselection()]
        if not rows or one and len(rows) != 1 or active and any(r["state"] != "active" for r in rows):
            raise ValueError("请核对选择数量与有效状态。")
        return rows

    def inspect(self):
        selection = self.list.curselection()
        text = "没有匹配的记忆。"
        if selection:
            row = self.rows[selection[0]]
            created = datetime.fromtimestamp(row["created"]).strftime("%Y-%m-%d") if row["created"] else "历史记录"
            expiry = datetime.fromtimestamp(row["expires"]).strftime("%Y-%m-%d") if row["expires"] else "长期"
            text = (f"有效期  {expiry}  ·  {created}  主题 {row['topic']}  编号 {row['id']}\n{memory.statistics(row)}\n"
                    + (f"后续版本 {row['replaced_by']}\n" if row["replaced_by"] else "") + row["detail"])
            if row.get("reason"):
                text = row["reason"]+"  "+str(row.get("relevance",""))+"\n"+text
        self.detail.configure(state="normal")
        self.detail.delete("1.0", "end")
        self.detail.insert("1.0", text)
        self.detail.configure(state="disabled")

    def edit(self):
        rows = self.selected()
        first = rows[0]
        self.write(first["kind"], first["title"], "\n".join(r["detail"] for r in rows), first["topic"],
                   [r["id"] for r in rows], expires=first["expires"])

    def write(self, kind="fact", title="", detail="", topic="", previous=(), recipe=(), baseline=0, expires=None):
        until = datetime.fromtimestamp(expires).strftime("%Y-%m-%d") if expires else ""
        result = Form(self.window, "记忆草稿 · 审阅后才会写入", [
            ("kind", "类型（事实、偏好、事件、操作经验、失败经验）", memory.KINDS[kind], 1),
            ("topic", "同一事实或偏好使用同一主题，例如「工作电脑·显卡」", topic, 1),
            ("expires", "失效日（本机时间，当日零点起失效，YYYY-MM-DD，留空长期有效）", until, 1),
            ("title", "标题", title[:180], 1), ("detail", "完整记忆", detail[:4000], 7)]).result
        if not result:
            return
        kinds = {v: k for k, v in memory.KINDS.items()}
        if result["kind"] not in kinds:
            raise ValueError("请使用列出的记忆类型。")
        result["kind"] = kinds[result["kind"]]
        date = result.pop("expires")
        expires = int(datetime.strptime(date, "%Y-%m-%d").timestamp()) if date else None
        conflicts = [r for r in memory.conflicts(self.path, **result) if r["id"] not in previous]
        if conflicts:
            self.display(conflicts)
            raise ValueError("存在同名、同内容或同主题冲突。请核对并选中要修正或合并的记录。")
        try:
            endpoint = Endpoint.configured("ICT_EMBEDDING")
        except ValueError:
            endpoint = None
        notice = (f"标题和详述将发往 {endpoint.base} 生成向量。" if endpoint else
                  "使用离线字词向量，可在本机检索，与其他向量模型分开。")
        if previous:
            notice += f"\n将替换 {len(previous)} 条旧记忆。原版本留存，新文本不继承旧附件或执行步骤。"
        if recipe:
            notice += "\n仅保存工具及参数建议，不保存操作授权。\n" + json.dumps(recipe, ensure_ascii=False)[:1300]
        if not messagebox.askyesno("保存此记忆", notice, parent=self.window):
            return
        def save():
            store = configured_memory(self.path, endpoint) if endpoint else memory.local_store(self.path)
            return memory.store_version(store, **result, previous=previous, recipe=recipe,
                                        baseline=baseline, expires=expires)
        if self.services.busy:
            raise ValueError("请等待正在执行的请求结束。")
        self.services.submit(save, lambda _: self.reload() if self.window.winfo_exists() else None)

    def invalidate(self):
        rows = self.selected()
        if messagebox.askyesno("失效", f"停止召回选中的 {len(rows)} 条记忆？仍保留历史。", parent=self.window):
            memory.invalidate(self.path, [r["id"] for r in rows])
            self.reload()

    def delete(self):
        row, = self.selected(True, False)
        if messagebox.askyesno("删除", f"永久删除该条记忆、向量和关联步骤？独立图库原图保留。\n{row['title']}",
                               default="no", parent=self.window):
            with closing(sqlite3.connect(self.path)) as db, db:
                memory.purge(db, row["id"])
            self.reload()

    def rate(self, success):
        row, = self.selected(True)
        state = self.session.s if self.session else {}
        used = row["id"] in state.get("used_hints", []) or row["id"] == state.get("recipe_id")
        decisions = state.get("decisions", 0) if used and state.get("state") == "done" else None
        steps = len(state["results"]) if decisions is not None else None
        if not memory.feedback(self.path, row["id"], state.get("id", self.vote), success, decisions, steps):
            raise ValueError("本次已评价过这条记录。")
        self.reload()

    def link(self, clear=False):
        self.session.require("ready", "paused")
        ids = [] if clear else [r["id"] for r in self.selected()]
        memory.linked(self.path,ids)
        if len(ids) > 3:
            raise ValueError("一次最多引用三条。")
        self.session.change("memory", hints=ids)
        self.refresh()
        self.window.destroy()

    def reuse(self):
        from .tasks import step
        row, = self.selected(True)
        recipe = json.loads(row["recipe"])
        if not recipe:
            raise ValueError("没有工具顺序。桌面控件经验请在原窗口按版本复用。")
        self.session.require("ready")
        memory.linked(self.path, [row["id"]])
        offset = len(self.session.s["results"])
        steps = [step(r["tool"], r["args"], offset+r["source"] if r.get("source") else 0,
                      why="历史建议，需重新选择输入并确认") for r in recipe]
        self.session.plan(steps, recipe=True)
        self.session.change("recipe", recipe_id=row["id"])
        memory.mark_used(self.path, [row["id"]], self.session.s["id"])
        self.refresh()
        self.window.destroy()

    def learn(self):
        s = self.session.s
        kind, detail, recipe = memory.task_lesson(s, self.session.catalog)
        self.write(kind, s["goal"], detail, recipe=recipe, baseline=s.get("decisions", 0))

    def preferences(self):
        items = sorted(memory.frequent(self.session.db), key=lambda r: -r[2])
        local = []
        if messagebox.askyesno("补充本机偏好线索", "同时从已保存的软件清单和最近 50 份整理草稿中"
                               "查找安装盘符与分类习惯吗？只在本机统计，保存前可修改或取消。",
                               default="no", parent=self.window):
            local = memory.specialist_preferences(self.services.library.path.parent)
        if not items and not local:
            raise ValueError("还没有找到重复的操作或偏好线索。")
        labels = [r[1] for r in local] + [
            f"{self.session.catalog.tools[k].title}  {a}  ·  {count} 次" for k, a, count in items]
        n = simpledialog.askinteger("选择偏好候选", "\n".join(f"{i+1}. {v}" for i, v in enumerate(labels[:20])),
                                    minvalue=1, maxvalue=min(len(labels), 20), parent=self.window)
        if n:
            if n <= len(local):
                topic, title, detail = local[n-1]
                self.write("preference", title, detail, topic)
                return
            key, args, count = items[n-len(local)-1]
            title = self.session.catalog.tools[key].title
            self.write("preference", title+"偏好", f"在 {count} 项任务中使用了 {title} 参数 {args}。",
                       key, recipe=[dict(tool=key, args=args)])
