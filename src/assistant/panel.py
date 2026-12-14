"""Desktop task center. Only the foreground UI can mint fresh inputs and approve a step."""
import json
import os
from pathlib import Path
from queue import SimpleQueue
import re
import sqlite3
from threading import Event, Thread
import tkinter as tk
from tkinter import filedialog, messagebox, simpledialog, ttk
from tkinter.scrolledtext import ScrolledText

from .builtin import build
from ..desk import planning
from .catalog import Context, MODES
from .knowledge import Knowledge
from .machine import windows, capture_once, packaged
from .runtime import Runtime
from .tasks import Journal, Session, STATES, TERMINAL, PROMPT, step
from ..screenshot_assistant import Endpoint
from ..desktop_forms import Form, chat_endpoint, structured
from ..memory_history import frequent, linked, mark_used, suggest
from ..windows_diagnostics import probe

RESULT = {"ok": "已核对", "confirmed": "用户核对", "unconfirmed": "未确认", "failed": "失败",
          "denied": "已拒绝", "missing": "缺少证据", "stopped": "已停止", "withdrawn": "已撤回",
          "undo_pending": "撤回中断，需核对"}


def requested(text):
    return re.match(r"^(?:/agent(?:\s|$)|/tasks(?:\s|$)|(?:请|帮我)?(?:通用助手|任务中心|电脑助手)[，,：: ]*)",
                    text.strip(), re.I)


def select_one(owner, title, labels):
    if not labels:
        raise ValueError("当前没有可选项。")
    w = tk.Toplevel(owner)
    w.title(title)
    w.transient(owner)
    box = tk.Listbox(w, width=88, height=min(18, len(labels)), exportselection=False)
    box.pack(fill="both", expand=True, padx=10, pady=10)
    for line in labels:
        box.insert("end", line)
    answer = []
    def accept(*_):
        if box.curselection():
            answer.append(box.curselection()[0])
            w.destroy()
    box.bind("<Double-1>", accept)
    ttk.Button(w, text="选择", command=accept).pack(pady=6)
    w.wait_visibility()
    w.grab_set()
    owner.wait_window(w)
    return answer[0] if answer else None


def confirm(owner, title, text):
    w = tk.Toplevel(owner)
    w.title(title)
    w.transient(owner)
    answer = []
    box = ScrolledText(w, width=78, height=21, wrap="word", padx=8, pady=8)
    box.pack(fill="both", expand=True)
    box.insert("1.0", text)
    box.configure(state="disabled")
    ttk.Button(w, text="取消", command=w.destroy).pack(side="left", padx=12, pady=10)
    def accept():
        answer.append(True)
        w.destroy()
    ttk.Button(w, text="确认", command=accept).pack(side="right", padx=12, pady=10)
    w.wait_visibility()
    w.grab_set()
    owner.wait_window(w)
    return bool(answer)


class TaskCenter:
    def __init__(self, owner, host, goal=""):
        self.host, self.services = host, host.screenshot_panel
        self.data = self.services.library.path.parent
        self.db = Journal(self.data / "assistant-tasks.sqlite3")
        self.catalog = build()
        self.active = None
        self.busy = False
        self.stop = Event()
        self.clips = []
        self.recommendations = []
        self.buttons = []
        w = self.window = tk.Toplevel(owner)
        w.title("电脑助手 · 任务中心")
        w.geometry("1000x700")
        w.minsize(780, 540)
        w.bind("<Destroy>", lambda ev: self.stop.set() if ev.widget == w else None)
        header = self.bar()
        self.goal = ttk.Entry(header)
        self.goal.pack(side="left", fill="x", expand=True, padx=3)
        self.goal.insert(0, goal)
        self.goal.focus_set()
        self.goal.bind("<Return>", lambda _: self.run(self.create))
        self.button(header, "新建任务", self.create)
        self.button(header, "任务历史", self.open)
        self.button(header, "记忆与经验", self.memory)
        self.button(header, "依赖与证据", self.dependencies)
        controls = self.bar()
        self.button(controls,"本机拆解或重排",self.local_plan)
        self.button(controls,"并行只读检查",self.parallel)
        self.button(controls,"多领域协作",self.team)
        self.button(controls,"任务预算",self.budget)
        self.button(controls,"接续历史任务",self.continue_task)
        self.button(controls,"核对目标",self.assess)
        self.button(controls,"移除分支",self.prune)
        self.status = tk.StringVar()
        ttk.Label(w, textvariable=self.status, padding=(10, 4), wraplength=760).pack(anchor="w")
        footer = self.bar("bottom")
        self.button(footer, "补充或改计划", self.note)
        self.button(footer, "暂停 / 恢复", self.pause)
        self.button(footer, "撤回副本", self.undo)
        self.button(footer, "重试", self.retry)
        self.button(footer, "结束", self.finish)
        self.button(footer, "取消任务", self.cancel)
        self.button(footer, "删除记录", self.delete)
        self.update_button = ttk.Button(footer, text="插话", command=self.interrupt)
        self.update_button.pack(side="right")
        self.run_when_stopped = False
        self.stop_button = ttk.Button(footer, text="停止当前步骤", command=self.stop.set)
        self.stop_button.pack(side="right")
        bar = self.bar("bottom")
        self.button(bar, "AI 规划或总结", self.think)
        self.button(bar, "核对并执行下一步", self.execute)
        self.button(bar, "连续生成副本", self.copy_chain)
        self.button(bar, "拒绝并反馈", self.reject)
        self.button(bar, "记录交接结果", self.verify)
        self.continuous = tk.BooleanVar(value=False)
        ttk.Checkbutton(bar, text="连续协助", variable=self.continuous).pack(side="left", padx=8)
        body = ttk.Panedwindow(w, orient="horizontal")
        body.pack(fill="both", expand=True, padx=8)
        sidebar = ttk.Frame(body, padding=4)
        body.add(sidebar, weight=1)
        self.search = ttk.Entry(sidebar)
        self.search.pack(fill="x")
        self.search.bind("<KeyRelease>", lambda _: self.lookup())
        self.items = tk.Listbox(sidebar, exportselection=False, width=34)
        self.items.pack(fill="both", expand=True, pady=5)
        self.items.bind("<<ListboxSelect>>", lambda _: self.describe())
        self.items.bind("<Double-1>", lambda _: self.run(self.append))
        self.help = tk.StringVar()
        ttk.Label(sidebar, textvariable=self.help, wraplength=250).pack(anchor="w", pady=5)
        self.prefer_local = tk.BooleanVar(value=os.getenv("ICT_PLANNER","direct")=="direct")
        ttk.Checkbutton(sidebar,text="普通任务优先本机规划",variable=self.prefer_local).pack(anchor="w")
        self.button(sidebar, "加入计划", self.append)
        self.button(sidebar, "剪贴板历史", self.clipboard)
        self.report = ScrolledText(body, width=64, height=20, state="disabled", wrap="word", padx=12, pady=8)
        body.add(self.report, weight=3)
        self.lookup()
        self.render()
        if goal:
            self.run(self.create)

    def bar(self, side="top"):
        bar = ttk.Frame(self.window, padding=(8, 5))
        bar.pack(fill="x", side=side)
        return bar

    def button(self, bar, name, action):
        b = ttk.Button(bar, text=name, command=lambda: self.run(action))
        b.pack(side="left", padx=2)
        self.buttons.append(b)

    def run(self, action):
        if self.busy:
            return
        try:
            action()
        except (ValueError, OSError, KeyError, TypeError, sqlite3.Error, tk.TclError) as exc:
            if self.window.winfo_exists():
                messagebox.showwarning("任务中心", str(exc), parent=self.window)
        if self.window.winfo_exists() and not self.busy:
            self.render()

    def background(self, work, advance=False):
        self.busy = True
        self.stop.clear()
        out = SimpleQueue()
        for btn in self.buttons:
            btn.configure(state="disabled")
        self.stop_button.configure(state="normal")
        self.update_button.configure(state="normal")
        self.status.set("处理中，可在当前请求返回或安全检查点停止。")
        def worker():
            try:
                work()
                out.put(None)
            except Exception as exc:
                out.put(exc)
        def poll():
            if out.empty():
                if self.active:
                    from ..desk.flows import progress
                    self.status.set("处理中 · "+progress(self.active.s).replace("\n"," · "))
                self.window.after(100, poll)
                return
            self.busy = False
            error = out.get()
            for btn in self.buttons:
                btn.configure(state="normal")
            if self.run_when_stopped:
                self.run_when_stopped = False
                if not error and self.active.s["state"] in {"paused", "ready", "review", "ask"}:
                    self.run(self.note)
            self.render()
            if error:
                messagebox.showwarning("任务暂停", str(error), parent=self.window)
            elif advance and self.continuous.get() and not self.stop.is_set():
                self.advance()
        Thread(target=worker, daemon=True).start()
        self.window.after(100, poll)

    def advance(self):
        state = self.active.s["state"]
        if state in ("review", "ready"):
            self.run(self.execute if state == "review" else self.think)

    def interrupt(self):
        self.stop.set()
        self.continuous.set(False)
        self.run_when_stopped = True
        self.status.set("等待本步骤停止后补充约束，已完成的操作保留。")

    def render(self):
        self.update_button.configure(state="disabled")
        self.stop_button.configure(state="disabled")
        lines = ["在顶部填写目标，点击「新建任务」。", "",
                 "可由 AI 按需查阅工具说明，也可以双击左侧工具自行安排。每次执行前都能修改计划。",
                 "任务保存在本机，包括描述、参数、反馈、证据摘要和输出位置。请勿输入密码或验证码。",
                 "中断后从任务历史继续，已执行的操作不会自动重放。"]
        self.status.set("选择本机工具或从历史恢复任务")
        if self.active:
            s = self.active.s
            self.status.set(f"{STATES[s['state']]}  ·  {len(s['results'])} 条结果  ·  {len(s['queue'])} 步待处理"
                            f"  ·  引用 {len(s['hints'])} 条记忆  ·  规划请求 {s.get('decisions',0)} 次")
            from ..desk.flows import progress
            lines = [s["goal"], *s["notes"],progress(s)]
            from .budget import report as budget_report
            if detail := budget_report(s):
                lines.append(detail)
            cache = self.active.derived.stats()
            if cache["entries"] or cache["saved"] or cache["bypassed"]:
                lines.append(f"本任务表格解析复用 {cache['saved']} 次，当前 {cache['bytes']} 字节，峰值 {cache['peak']} 字节，过期 {cache['expired']}，超限跳过 {cache['bypassed']}。")
            from ..desk.objectives import describe
            if report := describe(s):
                lines += ["", report]
            if s["state"] == "verify" and self.active.review_detail:
                lines.append(self.active.review_detail)
            if s["state"]=="ready" and s["results"] and s["results"][-1]["status"] in ("failed","missing"):
                lines.append("可用「本机拆解或重排」查看替代路径，原步骤不会重放。")
            if self.recommendations and s["state"] == "ready":
                lines += ["", "本机相关记忆 · 在「记忆与经验」中选择引用"] + self.recommendations
            if s["state"] == "done" and frequent(self.db):
                lines += ["", "发现重复使用的参数，可在「记忆与经验 → 偏好候选」核对保存。"]
            if s["state"]=="done":
                from ..desk.proactive import candidates
                if next(candidates(s),None):
                    lines.append("发现可能的长期偏好，可从工作台「时间线与记忆建议」提取核对。")
            if s["state"] in ("review", "paused") and self.active.expired_searches():
                lines += ["", "临时搜索候选已失效。点「重试」可保留后续步骤，重新选择目录和文件。"]
            if s["error"]:
                lines += ["", s["error"]]
            if s["question"]:
                lines += ["", "待补充  " + s["question"]]
            if s["state"] in ("verify", "running"):
                if s.get("pending"):
                    lines += ["", s["pending"]]
                lines += ["", "请先检查专项窗口或实际输出，再记录交接结果。不要重复执行。"]
            if s["answer"]:
                lines += ["", s["answer"], "证据编号  " + "、".join(map(str, s["refs"]))]
            if s["queue"]:
                lines += ["", "待核对计划"]
                from ..desk.objectives import planned_joins
                joins = planned_joins(s,s["queue"])
                for i, item in enumerate(s["queue"], len(s["results"])+1):
                    tool = self.catalog.tools.get(item["tool"])
                    source = f"  引用结果 {item['source']}" if item["source"] else ""
                    if i in joins:
                        source = "  汇合 "+"、".join(f"#{n}" for n in joins[i])
                    lines += [f"{i}. {tool.title if tool else item['tool']}  {item['args'] or ''}{source}", item["why"]]
            for row in reversed(s["results"]):
                n = row["id"]
                tool = self.catalog.tools.get(row["tool"])
                lines += ["", f"#{n}  {tool.title if tool else row['tool']} · {RESULT.get(row['status'], row['status'])}",
                          row["fact"]]
                if row.get("sources"):
                    lines.append("汇合来源 "+"、".join(f"#{parent}" for parent in row["sources"]))
                if n in self.active.private:
                    lines.append(self.active.private[n])
                elif row["receipt"]:
                    lines.append(row["receipt"].get("root") or row["receipt"].get("withdrawn", ""))
        self.report.configure(state="normal")
        self.report.delete("1.0", "end")
        self.report.insert("1.0", "\n".join(lines))
        self.report.configure(state="disabled")

    def require(self):
        if not self.active:
            raise ValueError("请先新建或打开任务。")
        return self.active

    def load(self, session):
        self.active = session
        self.continuous.set(False)
        from .recall import Index
        query = " ".join([session.s["goal"], *session.s.get("notes", [])[-2:]])
        hits = Index(self.services.memory_path).search(query, limit=3)
        self.recommendations = [r["title"]+" · "+r["reason"] for r in hits]
        self.search.delete(0, "end")
        self.search.insert(0, session.s["goal"][:150])
        self.lookup()

    def continue_task(self):
        old = self.active
        self.open()
        if self.active is not None and old is not self.active and self.active.s["state"] in ("ask","ready","review","paused"):
            self.note()

    def planner_call(self,session,mode,endpoint,data,role):
        from . import meter
        from .runtime import check_summary
        check_summary(data)
        import os
        layout = os.getenv("ICT_PLANNER_LAYOUT","A")
        if layout not in ("A","G"):
            raise ValueError("未知规划布局")
        rev = session.s["rev"]
        with meter.stage(session.s["id"],role,layout,mode):
            if mode=="agentarts":
                if os.getenv("ICT_AGENTARTS_V2")=="1":
                    endpoint.negotiate()
                    result = endpoint.measured(session.s["id"],data,rev,layout)
                else:
                    with meter.stage(session.s["id"],role,"A",mode), meter.attempt(endpoint.model,role):
                        result = endpoint.invoke(session.s["id"],data)
            else:
                result = structured(endpoint,PROMPT,data,layout=layout)
        if session.db.load(session.s["id"])["rev"]!=rev:
            raise ValueError("任务已变化，请重新规划。")
        return result

    def team(self):
        from ..desk.team import briefs,collaborate,recommend
        from .catalog import GROUPS
        session = self.require()
        session.require("ready")
        names = list(GROUPS)
        roles = recommend(session)
        initial = " ".join(str(names.index(k)+1) for k in roles) if len(roles)>=2 else ""
        hint = "当前目标推荐如下，编号可改" if initial else "当前目标建议单领域规划，如需协作请手选至少两个领域"
        lines = [f"{i+1} · {GROUPS[k]}"+(" ← "+"、".join(session.catalog.tools[t].title
                 for t in roles[k]) if k in roles else "") for i,k in enumerate(names)]
        raw = simpledialog.askstring("并行规划",hint+"，空格分隔。\n"+"\n".join(lines),
                                     initialvalue=initial,parent=self.window)
        if not raw:
            return
        ids = list(map(int,raw.split()))
        if any(i<1 or i>len(names) for i in ids):
            raise ValueError("请选择列出的编号。")
        requests = briefs(session,[names[i-1] for i in ids])
        from ..desk.flows import route
        mode = route(session,team=True)
        if mode=="offline":
            raise ValueError("本任务已选择本机规则，无法发送多领域请求。")
        if mode not in ("agentarts","direct"):
            raise ValueError("请核对规划模式。")
        endpoint = Runtime.configured() if mode=="agentarts" else chat_endpoint()
        if confirm(self.window,"批准本轮领域规划，结果只生成待核对步骤",
                   f"{endpoint.base} · {endpoint.model} · {len(ids)} 次请求\n"+
                   json.dumps(requests,ensure_ascii=False,indent=2)):
            def invoke(data):
                return self.planner_call(session,mode,endpoint,data,"team-"+data["group"])
            self.background(lambda:collaborate(session,requests,invoke,mode,self.stop.is_set,approved=True))

    def budget(self):
        session = self.require()
        from . import budget
        data = Form(self.window,"规划预算 · 0 关闭对应额度，预留为估算，未报告用量按预留计",[
            ("calls","累计规划请求上限 1–100",str(session.s.get("calls",40)),1),
            ("seconds","单轮规划秒数 5–900",str(session.s.get("seconds",180)),1),
            ("workers","并行检查及领域上限 2–4",str(session.s.get("workers",3)),1),
            ("recovery","失败时自动生成替代计划，0 关或 1 开",str(session.s.get("recovery",0)),1),
            ("custom","设置 token 和单价预算填 1，保留已有设置填 0","0",1)]).result
        if data:
            custom = data.pop("custom","0")
            if custom=="1":
                prices = Form(self.window,"规划预留 · 使用统一报价，不含平台附加费，不保证实际账单上限",[
                    (k,label,str(session.s.get(k,0)),1) for k,label in budget.FIELDS]).result
                if not prices:
                    return
                data.update(prices)
            elif custom!="0":
                raise ValueError("请填写 0 或 1")
            values = {k:int(v) for k,v in data.items()}
            if not (1<=values["calls"]<=100 and 5<=values["seconds"]<=900 and 2<=values["workers"]<=4 and values["recovery"] in (0,1)):
                raise ValueError("预算范围无效。")
            budget.validate(values)
            session.change("limits",**values)

    def assess(self):
        from ..desk.intent import summary
        session = self.require()
        if confirm(self.window,"仅核对本机记录","如有输出，将读取已记录的文件以校验内容。"):
            from ..desk.objectives import local_evidence
            from ..desk.intent import finish_issue
            issues = {}
            report = summary(session,issues=issues)
            if session.s["state"]=="ready" and not session.s.get("retry_tail"):
                replaced = {r["replaces"] for r in session.s["results"] if r.get("replaces") and r["status"]=="ok"}
                broken = [r["id"] for r in session.s["results"] if r["status"]=="ok" and r["id"] not in replaced
                          and r["receipt"].get("files") and r["id"] in issues]
                if broken:
                    from ..desk.dependencies import repair_graph
                    from ..desk.execution import preview
                    try:
                        draft,links,origins = repair_graph(session,broken)
                    except ValueError as exc:
                        report += "\n无法自动重建 · "+str(exc)
                    else:
                        edges = "\n".join(f"#{n} 汇合 {ids}" for n,ids in links.items())
                        if confirm(self.window,"只重建无法核验的副本及下游，保留旧版",
                                   preview(session,draft)+"\n"+edges):
                            self.continuous.set(False)
                            session.change("repair",queue=draft,repair_links=links,repair_origins=origins,state="review",error="")
                            return
            refs = local_evidence(session.s)
            if not refs or finish_issue(session.s, refs):
                messagebox.showinfo("目标、证据和依赖",report,parent=self.window)
            elif confirm(self.window, "本人已核对最终效果，在本机结案", report +
                         "\n确认后将再次验证所引用的文件，记录本机验收结果，不请求模型。"):
                session.decide(dict(action="finish", answer="已通过本机核验并由本人确认。", evidence=refs))

    def prune(self):
        from ..desk.intent import without,compare,plan_delta
        session = self.require()
        index = select_one(self.window,"移除此项和依赖它的后续步骤",
                           [self.catalog.tools[p["tool"]].title for p in session.s["queue"]])
        if index is not None:
            steps = without(session,index)
            changes = plan_delta(session,session.s["queue"],steps)
            if confirm(self.window,"核对移除范围",changes+"\n\n"+(compare(session,steps) or "清空待办")):
                session.change("prune",queue=steps,state="review" if steps else "ready")

    def local_plan(self):
        from ..desk.intent import compare,clarify,plan_delta
        session = self.require()
        session.require("ready","review","paused","ask")
        from ..desk.objectives import describe, parse
        goals = parse(session.s)
        if goals and goals.questions:
            messagebox.showinfo("请先核对目标", describe(session.s), parent=self.window)
            return
        steps = planning.propose(session)
        if not steps:
            if not session.s["queue"] and not session.s["results"]:
                session.change("clarify",state="ask",question=clarify(session.s))
                return self.note()
            raise ValueError("没有明确可用的新步骤，请核对目标或用 AI 规划。")
        from ..desk.execution import preview
        from ..desk.objectives import compact_option
        other = compact_option(session, steps)
        if other:
            choice = select_one(self.window, "比较生成方案", [
                f"逐步生成 · {len(steps)} 步，保留压缩前 PDF，便于逐步复核",
                f"合并生成 · {len(other)} 步，少写一组副本，超限不发布 PDF"])
            if choice is None:
                return
            if choice:
                steps = other
        text = preview(session,steps)
        current = session.s["queue"]
        if not current and session.s.get("retry_tail"):
            from ..desk.execution import retry_tail
            try:
                current = retry_tail(session)
            except ValueError:
                current = []
            text = "替换后原重试计划将清空。\n"+text
        if current:
            text = (plan_delta(session,current,steps)+"\n\n当前方案\n"+compare(session,current)
                    +"\n\n候选方案\n"+text)
        if confirm(self.window,"仅替换未执行计划，保留已有结果",text):
            session.validate_plan(steps, model=False, recipe=True)
            session.change("replan",state="review",queue=steps,error="",question="")

    def dependencies(self):
        from ..desk.dependencies import ledger
        confirm(self.window,"依赖与证据 · 仅预览",ledger(self.require()))

    def parallel(self):
        session = self.require()
        session.require("review")
        names = []
        from ..desk.dependencies import batch_size
        for item in session.s["queue"][:batch_size(session)]:
            if item["tool"] not in planning.READS or item["source"]:
                break
            names.append(self.catalog.tools[item["tool"]].title+" "+str(item["args"]))
        if len(names)<2:
            raise ValueError("队首需要至少两项独立本机只读检查。")
        if confirm(self.window,"授权本次并行检查","\n".join(names)):
            host = self.host
            w = host.window
            binding = (host.capture_group,w.pid,w.started) if w else None
            ctx = Context(self.data,probe,host.performance.log,binding,cancel=self.stop.is_set)
            self.background(lambda:planning.parallel(session,ctx,approved=True))

    def create(self):
        if ("项目" not in self.goal.get() and
                re.search(r"^(接着|接上次|继续上次|继续昨天|恢复上次)",self.goal.get().strip()) and self.db.recent()):
            self.continue_task()
            return
        self.load(Session.create(self.db, self.catalog, self.goal.get()))
        self.goal.delete(0, "end")

    def open(self):
        rows = self.db.recent()
        n = select_one(self.window, "打开或恢复任务", [f"{at[:16]} UTC · {STATES[state]} · {goal}"
                                                   for _, at, state, goal in rows])
        if n is not None:
            self.load(Session(self.db, self.catalog, self.db.load(rows[n][0])))

    def lookup(self):
        self.keys = []
        self.items.delete(0, "end")
        found = self.catalog.search(self.search.get()[:4000],all_cards=True)
        for card in found["cards"]:
            self.keys.append(card["id"])
            self.items.insert("end", f"{card['name']}  ·  {card['effect']}")
        self.items.selection_set(0)
        self.describe()

    def describe(self):
        if self.items.curselection():
            t = self.catalog.tools[self.keys[self.items.curselection()[0]]]
            self.help.set(t.manual()["input"] + "。 " + t.result + "。 " + t.help)

    def append(self):
        session = self.require()
        session.require("ready", "review")
        if not self.items.curselection():
            return
        key = self.keys[self.items.curselection()[0]]
        tool = self.catalog.tools[key]
        args = {}
        for k, spec in tool.args.items():
            if isinstance(spec, tuple):
                n = select_one(self.window, f"{tool.title} · {k}", spec)
                v = None if n is None else spec[n]
            elif isinstance(spec, list):
                v = simpledialog.askinteger(tool.title, f"{k}  {spec[0]}–{spec[1]}\n{tool.help}",
                                            minvalue=spec[0], maxvalue=spec[1], parent=self.window)
            else:
                v = simpledialog.askstring(tool.title, spec, parent=self.window)
            if v is None:
                return
            args[k] = v
        source = 0
        if key not in ("cross_check","cross_tables") and tool.source in ("files", "convert", "restore", "screen"):
            previous = [row for row in session.s["results"] if session.file_count(row)]
            options = [(r["id"], f"#{r['id']}  {r['fact']}") for r in previous]
            for i, prior in enumerate(session.s["queue"], len(session.s["results"])+1):
                before = self.catalog.tools[prior["tool"]]
                if before.mode == "create" or before.key in {"download", "find", "dated_find", "locate_game", "word", "excel", "slides", "pdf", "translate", "batch", "game_clip", "daily_lab", "submit_pack"}:
                    options.append((i, f"#{i}  计划中的 {before.title}"))
            if options:
                n = select_one(self.window, "输入来源", ["重新选择文件"] + [label for _, label in options])
                if n is None:
                    return
                source = options[n-1][0] if n else 0
        item = step(key, args, source)
        session.validate(item, planned=session.s["queue"])
        if len(session.s["queue"]) + len(session.s["results"]) >= 40:
            raise ValueError("任务已达 40 步。")
        session.change("append", queue=session.s["queue"]+[item], state="review", error="")

    def memory(self):
        Knowledge(self.window, self.services, self.active, self.render)

    def think(self):
        session = self.require()
        session.require("ready")
        from ..desk.flows import route,first_manuals
        mode = route(session,prefer_local=self.prefer_local.get())
        if mode=="offline":
            from ..desk.objectives import local_evidence
            self.continuous.set(False)
            if session.s.get("retry_tail"):
                return self.retry()
            if local_evidence(session.s):
                return self.assess()
            return self.local_plan()
        if mode not in ("direct", "agentarts"):
            raise ValueError("ICT_PLANNER 应为 direct 或 agentarts。")
        endpoint = Runtime.configured() if mode == "agentarts" else chat_endpoint()
        refs = linked(self.services.memory_path, session.s["hints"])
        def payload(data):
            return {**data, "hints": refs}
        initial = payload(session.payload())
        manuals = first_manuals(session)
        if manuals:
            initial["manuals"] = [session.catalog.tools[k].manual() for k in manuals]
        notice = (f"接收端  {endpoint.base} · {endpoint.model}\n仅授权这一轮规划，最多 10 次请求。"
                  "后续检索只追加工具说明、查询范围及校验提示。核对任务原文、记忆与结果摘要。\n\n"
                  + json.dumps(initial, ensure_ascii=False, indent=2))
        if confirm(self.window, "确认规划请求", notice):
            if manuals:
                session.change("preview_manuals",expanded=manuals)
            def ask(data):
                current = linked(self.services.memory_path, session.s["hints"])
                if current != refs:
                    raise ValueError("引用的记忆已变更，请重新核对。")
                mark_used(self.services.memory_path, session.s["hints"], session.s["id"])
                return self.planner_call(session,mode,endpoint,payload(data),"planner")
            self.background(lambda: session.think(ask, self.stop.is_set, provider=mode), True)

    def vision(self, ctx):
        from io import BytesIO
        from PIL import ImageTk
        from .documents import PICTURES, picture
        from .outputs import inputs
        endpoint = Endpoint.configured("ICT_VISION")
        choice = select_one(self.window, "屏幕内容来源", ["选择已有截图", "指定一个普通窗口，截取一次"])
        if choice is None:
            return False
        if choice:
            rows = windows()
            labels = [f"{w.executable}  PID {w.pid}  ·  {title}" for w, title in rows]
            n = select_one(self.window, "选择截图窗口", labels)
            if n is None or not confirm(self.window, "仅在本机捕获一帧，稍后单独核对发送", labels[n]):
                return False
            raw = capture_once(rows[n])
        else:
            name = filedialog.askopenfilename(parent=self.window, title="选择本次截图")
            if not name:
                return False
            ctx.inputs = (Path(name),)
            raw, = inputs(ctx, PICTURES, maximum=1, limit=20*1024**2).values()
        image = picture(raw).convert("RGB")
        image.thumbnail((1800, 1800))
        data = BytesIO()
        image.save(data, format="PNG")
        if data.tell() > 6*1024**2:
            raise ValueError("预览过大，请裁剪后重试。")
        ctx.preview = data.getvalue()
        ctx.text = simpledialog.askstring("本次问题", "只发送本次问题和预览图。", initialvalue="请解释界面和报错。",
                                          parent=self.window)
        if not ctx.text:
            return False
        preview = tk.Toplevel(self.window)
        preview.title("核对截图是否含隐私信息")
        image.thumbnail((760, 480))
        photo = ImageTk.PhotoImage(image, master=preview)
        ttk.Label(preview, image=photo).pack()
        preview.wait_visibility()
        try:
            if not messagebox.askyesno("授权单次图像分析", f"向 {endpoint.base}（{endpoint.model}）发送此图和问题？"
                                       f"\n{ctx.text}", parent=preview, default="no"):
                return False
        finally:
            if preview.winfo_exists():
                preview.destroy()
        ctx.vision = endpoint.vision
        return True

    def context(self, item, tool, batch=None):
        host = self.host
        target = host.window
        binding = (host.capture_group, target.pid, target.started) if target else None
        ctx = Context(self.data, probe, host.performance.log, binding, cancel=self.stop.is_set)
        source = tool.source
        note = []
        if item["source"]:
            row = self.active.s["results"][item["source"]-1]
            if row["receipt"].get("files"):
                note.append(f"读取结果 #{row['id']}  {row['receipt']['root']}，将重新检查内容。")
            else:
                options = self.active.candidates[item["source"]]
                values = Form(self.window, "从本机候选中选择", [
                    ("list", "候选文件（编辑列表不会改变原编号）",
                     "\n".join(f"{i}. {p}" for i, (p, _) in enumerate(options, 1)), 10),
                    ("ids", "输入编号，多个用空格分隔", "1" if len(options) == 1 else "", 1)]).result
                if not values:
                    return None
                ids = list(map(int, values["ids"].split()))
                if not ids or len(set(ids)) != len(ids) or min(ids) < 1 or max(ids) > len(options):
                    raise ValueError("请核对候选编号。")
                ctx.inputs = tuple(options[i-1][0] for i in ids)
                note.extend(map(str, ctx.inputs))
        elif source in ("files", "convert", "restore", "screen"):
            from .exchange import CARDS
            rows = [r for r in self.active.s["results"] if r["status"]=="ok" and r["receipt"].get("files")]
            if not batch and len(rows)>=2 and tool.key in set(CARDS) | {"checked_zip"}:
                recommended = self.active.s.get("repair_links",{}).get(str(len(self.active.s["results"])+1),[])
                if not recommended:
                    from ..desk.objectives import join_suggestion
                    recommended = join_suggestion(self.active.s,item)
                raw = simpledialog.askstring("多路输入","按顺序填写结果编号，用空格分隔。留空手选文件。\n"+
                    "\n".join(f"#{r['id']} {r['tool']} · {len(r['receipt']['files'])} 份" for r in rows),initialvalue=" ".join(map(str,recommended)),parent=self.window)
                if raw is None:
                    return None
                if raw.strip():
                    from ..desk.dependencies import join_inputs
                    ctx.sources = tuple(map(int,raw.split()))
                    note.append("汇合结果 "+str(ctx.sources))
                    paths = list(map(str,join_inputs(self.active,item,ctx.sources)))
            if not ctx.sources:
                paths = filedialog.askopenfilenames(parent=self.window, title="选择本次输入文件")
            if not paths:
                return None
            ctx.inputs = tuple(map(Path, paths))
            note.extend(paths)
        elif source == "folder":
            ctx.root = filedialog.askdirectory(parent=self.window, mustexist=True, title="选择本次授权的目录")
            if not ctx.root:
                return None
            note.append("检查范围  " + ctx.root)
        elif source == "url":
            values = Form(self.window, "仅输入无密钥的公开直链", [
                ("url", "下载地址（HTTPS，不含登录信息）", "", 2),
                ("digest", "发行方 SHA-256（可选）", "", 1)]).result
            if not values:
                return None
            ctx.text = (values["url"], values["digest"])
            note.extend(ctx.text)
        elif source == "vision":
            return ctx if self.vision(ctx) else None
        elif source == "clip":
            note.append("读取当前剪贴板并将结果保留在本窗口历史，最长 20 条。")
        elif source == "notifications":
            values = Form(self.window, "手动选择通知", [("text", "每行一条，限 24000 字", "", 10)]).result
            if not values or len(values["text"]) > 24000:
                return None
            ctx.text = values["text"]
        elif source == "app":
            apps = packaged(ctx.reader)
            n = select_one(self.window, "选择已安装应用", [name for name, _ in apps])
            if n is None:
                return None
            ctx.window = apps[n]
            note.extend(ctx.window)
        elif source == "window":
            rows = windows()
            labels = [f"{w.executable}  PID {w.pid}  ·  {title}" for w, title in rows]
            n = select_one(self.window, "选择当前操作的窗口", labels)
            if n is None:
                return None
            ctx.window = rows[n][0]
            note.append(labels[n])
        from ..desk.revisions import supports,TRANSFORMS
        if not batch and (tool.key=="cross_check" or tool.key in TRANSFORMS):
            previous = [r for r in self.active.s["results"] if supports(tool.key,r)]
            if previous:
                n = select_one(self.window,"选择旧版以复用未变的输出，仍需读取当前输入",["全部重新生成"]+
                               [f"#{r['id']} · {r['receipt']['root']}" for r in previous])
                if n is None:
                    return None
                if n:
                    old = previous[n-1]
                    ctx.reuse_result = old["id"]
                    note.append(f"复读 #{old['id']} 的副本，核验一致才复用。原目录保留。"+
                                old["receipt"]["root"])
        if tool.key=="key_align":
            values = Form(self.window,"按所选文件顺序，键列名称可不同",[
                ("left","左表键列名，如学号","",1),("right","右表键列名，如编号","",1)]).result
            if not values:
                return None
            ctx.text = (values["left"].strip(),values["right"].strip() or values["left"].strip())
            if not ctx.text[0]:
                raise ValueError("请填写左表键列名。")
            note.append("左表键列 "+ctx.text[0]+"，右表键列 "+ctx.text[1])
        if tool.key in ("named_copy", "checked_zip"):
            label = "必交类别或名称关键词，空格分隔，例如 报告 源码 截图" if tool.key == "checked_zip" else (
                "学号" if item["args"]["rule"] == "学号" else "新文件名（不含扩展名）")
            initial = ""
            if tool.key == "checked_zip":
                from ..desk.materials import requirements
                from ..desk.objectives import size
                notice_text = Form(self.window, "粘贴通知，内容只用于本次本机提取",
                                   [("text","核对原文，可留空直接填写清单",self.active.s["goal"],5)]).result
                if not notice_text:
                    return None
                initial, _ = requirements(notice_text["text"])
                cap = size(notice_text["text"])
                if cap and cap < item["args"]["maximum"]:
                    raise ValueError(f"通知上限更严格（{cap} 字节），请先用「补充或改计划」修改上限。")
            ctx.text = simpledialog.askstring("仅在本机使用", label, initialvalue=initial, parent=self.window)
            if not ctx.text:
                return None
            note.append("本机输入  " + ctx.text)
        if source in ("convert", "restore", "output", "url"):
            ctx.destination = filedialog.askdirectory(parent=self.window, mustexist=True, title="选择新副本的父目录")
            if not ctx.destination:
                return None
            note.append("新建于  " + ctx.destination)
        if tool.key in ("performance", "trial"):
            note.append(f"游戏与进程  {binding[:2]}" if binding else "未绑定游戏。")
        notice = "\n".join([tool.title, MODES[tool.mode], tool.manual()["risk"], item["why"], str(item["args"]), tool.help, *note])
        if batch:
            from ..desk.execution import preview
            from ..file_agent import _identity
            ctx.identities = {Path(p):_identity(Path(p).stat()) for p in ctx.inputs}
            details = [session_tool.help for session_tool in
                       (self.catalog.tools[p["tool"]] for p in batch)]
            notice += "\n\n"+preview(self.active,batch)+"\n"+"\n".join(details)
            notice += "\n只允许本次列出的副本链，共用输出目录。失败或变更将停止，已写副本保留。"
        from .approval import Approval
        if not batch and source!="clip":
            ctx.approval = Approval(self.active,ctx)
        if not confirm(self.window, "批准本次副本链" if batch else "只批准当前步骤", notice):
            return None
        if source == "clip":
            ctx.text = self.window.clipboard_get()
        return ctx

    def copy_chain(self):
        from ..desk.execution import segment, run_segment
        session = self.require()
        snapshot = segment(session)
        _, items = snapshot
        name = ""
        if items[-1]["tool"] == "named_copy":
            name = simpledialog.askstring("仅在本机使用", "学号或新名称，不含扩展名", parent=self.window)
            if not name:
                return
        ctx = self.context(items[0], self.catalog.tools[items[0]["tool"]], items)
        if not ctx or name and not confirm(self.window, "核对最终名称", name):
            return
        self.continuous.set(False)
        self.background(lambda: run_segment(session, snapshot, ctx, name, approved=True))

    def execute(self):
        session = self.require()
        session.require("review")
        item = session.s["queue"][0]
        tool = session.validate(item)
        if tool.key=="file_manager":
            from ..desk.intent import intent
            if intent(session.s)[3] and not confirm(self.window,"确认备份范围",
                    "将重新读取备份核对完整性。请确认备份覆盖准备整理的文件；如有遗漏请取消。\n"+
                    "\n".join(str(r["receipt"].get("root","")) for r in session.s["results"] if r["tool"]=="backup")):
                return
        revision = session.s["rev"]
        ctx = self.context(item, tool)
        if session is not self.active or session.s["rev"]!=revision:
            raise ValueError("任务已经变化，请重新核对。")
        if not ctx:
            return
        from .approval import Approval
        approval = getattr(ctx,"approval",None) or Approval(session,ctx)
        if tool.mode == "panel":
            approval.consume(session,ctx)
            goal = "\n".join([session.s["goal"], *session.s["notes"]])
            if item["source"]:
                from ..companion.workflows import read_draft, present
                receipt = session.s["results"][item["source"]-1]["receipt"]
                draft = read_draft(ctx,receipt,tool.key)
                if not confirm(self.window, "核对交给本机专项窗口的草稿", draft):
                    return
                session.handoff(lambda key: present(self.catalog.handlers[key](self.host, self.window, goal),key,draft))
            else:
                panel = session.handoff(lambda key: self.catalog.handlers[key](self.host, self.window, goal))
                planning.handoff(panel,session,self.render)
            return
        def perform():
            approval.consume(session,ctx)
            session.perform(ctx)
            if tool.key == "clipboard" and session.s["results"][-1]["status"] == "ok":
                self.clips = [session.private[len(session.s["results"])], *self.clips][:20]
        self.background(perform, True)

    def clipboard(self):
        query = simpledialog.askstring("剪贴板历史", "本窗口内搜索，留空列出全部", parent=self.window)
        if query is None:
            return
        matches = [s for s in self.clips if query.casefold() in s.casefold()]
        n = select_one(self.window, "选择文本", [s[:90] for s in matches])
        if n is not None and confirm(self.window, "复制并替换当前剪贴板", matches[n]):
            self.window.clipboard_clear()
            self.window.clipboard_append(matches[n])

    def note(self):
        session = self.require()
        message = simpledialog.askstring("更新目标或约束", session.s["question"] +
                    "\n单独输入「改成 2 MB」可更新唯一待办上限。其他补充清空旧待办，已完成结果保留。", parent=self.window)
        if message:
            from ..desk.execution import resize
            if resize(session, message):
                self.continuous.set(False)
                return
            pending = session.s["queue"] or session.s.get("retry_tail",[])
            if pending:
                names = "\n".join(self.catalog.tools[item["tool"]].title for item in pending)
                if not confirm(self.window,"确认更新目标",
                               f"将清空以下 {len(pending)} 步待办或重试计划，保留已完成结果。\n{names}\n\n补充内容：{message}"):
                    return
            session.note(message)
            if self.continuous.get():
                self.advance()

    def reject(self):
        session = self.require()
        session.require("review")
        text = simpledialog.askstring("拒绝本步", "补充建议（可留空）。剩余计划将作废。", parent=self.window)
        if text is not None:
            session.reject(text)
            if self.continuous.get():
                self.advance()

    def verify(self):
        session = self.require()
        session.require("running", "verify")
        if session.s.get("withdrawal"):
            if confirm(self.window, "重新核对撤回结果", session.s["pending"]):
                self.background(lambda: session.resolve_withdrawal(session.s["withdrawal"]))
            return
        if session.s.get("staged"):
            receipt = session.s["staged"]
            answer = messagebox.askyesnocancel("恢复中断的副本",
                "请先确认原进程已停止，并核对文件用途和内容。\n"+receipt["root"]+
                f"\n预计 {len(receipt['files'])} 个文件。是将复读并核对清单，匹配才登记，不会再次写入。"
                "否将记录未完成并保留现场。取消可稍后处理。",parent=self.window,default="cancel")
            if answer is True:
                self.background(lambda:session.recover_output(approved=True))
            elif answer is False:
                session.reconcile(False,"本人未确认副本，现场保留。")
            return
        ok = messagebox.askyesnocancel("核对实际状态", "先确认旧操作已经停止。实际目标已达成吗？\n"
                                       "是：记录已核对。否：记录未完成。取消：保持待核对。",
                                       parent=self.window, default="cancel")
        if ok is not None:
            note = simpledialog.askstring("核对结果", "说明实际结果。请勿提供密码或个人数据。", parent=self.window)
            if note:
                session.reconcile(ok, note)
                if self.continuous.get():
                    self.advance()

    def pause(self):
        s = self.require()
        self.continuous.set(False)
        s.resume() if s.s["state"] == "paused" else s.pause()

    def retry(self):
        s = self.require()
        if s.s["state"] in ("review", "paused") and (expired := s.expired_searches()):
            detail = "\n".join(f"#{n}  {s.catalog.tools[item['tool']].title}  {item['args']}"
                               for n, item in expired.items())
            if confirm(self.window, "重新安排查找，保留后续步骤",
                       detail + "\n只更新待审计划。需重新选择目录和候选文件，后续步骤逐项确认。"):
                self.continuous.set(False)
                s.refresh_searches()
            return
        s.require("ready", "paused")
        if len(s.s["results"]) >= 40 or s.s["queue"]:
            raise ValueError("已有待办或已达步数上限。")
        from ..desk.execution import retry_tail, preview
        if s.s.get("retry_tail"):
            from ..desk.dependencies import defer_blocked
            retry = retry_tail(s)
            alternative = defer_blocked(s,retry)
            if alternative:
                choice = select_one(self.window,"选择恢复顺序，所有步骤仍需重新核对",
                                    ["保留原顺序","先做独立分支，将受阻步骤和依赖它的步骤移到最后"])
                if choice is None:
                    return
                if choice==1:
                    retry = alternative
            if retry and confirm(self.window, "先确认上一步未产生需保留的部分结果，仅恢复待办", preview(s,retry)):
                self.continuous.set(False)
                s.change("retry", state="review", queue=retry, error="")
            return
        previous = [r for r in s.s["results"] if r["status"] in ("failed", "missing", "stopped", "unconfirmed")]
        n = select_one(self.window, "先核对上次实际结果，重新安排一个步骤",
                       [f"#{r['id']} · {r['tool']} · {r['fact']}" for r in previous])
        if n is not None:
            item = previous[n]["step"]
            s.validate(item)
            s.change("retry", queue=[item], state="review", error="")

    def finish(self):
        self.require().close()

    def cancel(self):
        self.require().close(True)

    def undo(self):
        s = self.require()
        items = [row for row in s.s["results"] if row["status"]=="ok" and row["receipt"].get("files")]
        n = select_one(self.window, "选择要撤回的输出", [r["receipt"]["root"] for r in items])
        if n is None:
            return
        from ..desk.execution import undo_plan, undo_chain
        selected = items[n]
        rows = undo_plan(s, selected["id"])
        if len(rows)>1:
            choice = select_one(self.window, "选择撤回范围", ["只撤回所选副本","连同依赖它生成的副本，逆序撤回"])
            if choice is None:
                return
            if choice == 0:
                rows = [selected]
        paths = "\n".join(f"#{r['id']} · {r['receipt']['root']}" for r in rows)
        if confirm(self.window, "核对撤回清单",
                   paths+"\n依次移至同级撤回目录，清空待办。中断或变更时停止，已撤回项保留。"):
            self.continuous.set(False)
            if len(rows)==1:
                self.background(lambda: s.undo(selected["id"]))
            else:
                self.background(lambda: undo_chain(s,rows,self.stop.is_set,approved=True))

    def delete(self):
        s = self.require()
        if s.s["state"] not in TERMINAL:
            raise ValueError("请先核对并结束或取消任务。")
        if messagebox.askyesno("删除本机记录", "输出文件与单独保存的记忆保留，删除后无法从这里撤回副本。"
                               "\n确定删除任务历史？", parent=self.window, default="no"):
            self.db.remove(s.s)
            self.active = None
