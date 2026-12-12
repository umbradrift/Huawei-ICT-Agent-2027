"""Review a combined check, run locally, and optionally ask for an evidence-based summary."""
import json
from queue import SimpleQueue
from threading import Event, Thread
import tkinter as tk
from tkinter import filedialog, ttk
from tkinter.scrolledtext import ScrolledText

from . import computer_agent as agent
from .desktop_forms import chat_endpoint, structured
from .windows_diagnostics import probe


class ComputerPanel:
    def __init__(self, owner, host, goal=""):
        self.host = host
        self.services = host.screenshot_panel
        self.cancel = Event()
        self.busy = False
        self.result = None
        w = self.window = tk.Toplevel(owner)
        w.title("电脑助手 · 联合排查")
        w.minsize(660, 490)
        w.bind("<Destroy>", lambda e: self.cancel.set() if e.widget == w else None)
        body = ttk.Frame(w, padding=12)
        body.pack(fill="both", expand=True)
        ttk.Label(body, text="描述问题，核对检查项后开始。只读排查可离线运行。").pack(anchor="w")
        self.goal = tk.StringVar(value=goal)
        self.entry = ttk.Entry(body, textvariable=self.goal)
        self.entry.pack(fill="x", pady=6)
        self.entry.focus_set()
        self.entry.bind("<Return>", lambda _: self.select(agent.suggest(self.goal.get())))
        self.flags = {}
        self.controls = [self.entry]
        for key, name in agent.TOOLS.items():
            self.flags[key] = tk.BooleanVar()
            box = ttk.Checkbutton(body, text=name, variable=self.flags[key])
            box.pack(anchor="w")
            self.controls.append(box)
        bar = ttk.Frame(body)
        bar.pack(fill="x", pady=6)
        for text, command in [("本机建议", lambda: self.select(agent.suggest(self.goal.get()))),
                              ("AI 拟定计划", self.propose), ("开始只读检查", self.start),
                              ("AI 分析上次报告", self.summarize)]:
            btn = ttk.Button(bar, text=text, command=command)
            btn.pack(side="left", padx=(0, 6))
            self.controls.append(btn)
        self.stop = ttk.Button(bar, text="停止检查", command=self.cancel.set, state="disabled")
        self.stop.pack(side="right")
        self.note = tk.StringVar()
        ttk.Label(body, textvariable=self.note, wraplength=620).pack(anchor="w")
        self.text = ScrolledText(body, width=84, height=17, wrap="word", state="disabled")
        self.text.pack(fill="both", expand=True, pady=6)
        self.links = ttk.Frame(body)
        self.links.pack(fill="x")
        self.select(agent.suggest(goal))

    def select(self, steps):
        for key, value in self.flags.items():
            value.set(key in steps)
        self.note.set("请核对勾选项。目录统计会单独请求选择范围。" if steps else
                      "请手动勾选检查项，或修改描述后按回车。")

    def display(self, value):
        self.text.configure(state="normal")
        self.text.delete("1.0", "end")
        self.text.insert("1.0", value)
        self.text.configure(state="disabled")

    def submit(self, work, done, checking=False):
        if self.busy:
            return
        self.busy = True
        self.cancel.clear()
        queue = SimpleQueue()
        for item in self.controls:
            item.configure(state="disabled")
        self.stop.configure(state="normal" if checking else "disabled")
        self.note.set("准备检查…" if checking else "等待模型响应…")

        def worker():
            try:
                result = work(lambda k: queue.put(("progress", agent.TOOLS[k])))
                queue.put(("done", result))
            except Exception as exc:
                queue.put(("error", str(exc)))

        def poll():
            while not queue.empty():
                action, value = queue.get()
                if action == "progress":
                    self.note.set("正在检查  " + value)
                    continue
                self.busy = False
                self.stop.configure(state="disabled")
                for item in self.controls:
                    item.configure(state="normal")
                if action == "error":
                    self.note.set("本次任务未完成。 " + value[:180])
                else:
                    done(value)
                return
            if self.cancel.is_set():
                self.note.set("正在停止，等待当前采样返回…")
            self.window.after(80, poll)

        Thread(target=worker, daemon=True).start()
        self.window.after(80, poll)

    def start(self):
        goal = self.goal.get().strip()
        steps = tuple(k for k, v in self.flags.items() if v.get())
        if not steps or not 1 <= len(goal) <= 4000:
            self.note.set("请填写 1 至 4000 字的任务并勾选检查项。")
            return
        root = None
        if "space" in steps:
            root = filedialog.askdirectory(parent=self.window, mustexist=True, title="选择本次只读统计范围")
            if not root:
                self.note.set("已取消，本次没有启动任何检查。")
                return
        target = self.host.window
        binding = (self.host.capture_group, target.pid, target.started) if target else None
        data, log = self.services.library.path.parent, self.host.performance.log
        self.result = None
        self.display("")
        for button in self.links.winfo_children():
            button.destroy()
        self.submit(lambda progress: agent.run(goal, steps, data=data, reader=probe, log=log,
                    binding=binding, root=root, cancel=self.cancel.is_set, progress=progress),
                    self.finished, checking=True)

    def finished(self, result):
        self.result = result
        self.display(result.render())
        self.note.set("检查已停止。" if result.stopped else "报告已生成。下方可打开相应专项助手。")
        for key, title in [("health", "故障诊断"), ("software", "软件管理"),
                           ("performance", "游戏性能调优"), ("space", "磁盘空间")]:
            if any(row.tool == key for row in result.rows):
                ttk.Button(self.links, text=title,
                           command=lambda k=key: self.host.open_specialist(self.window, k, result.goal)
                           ).pack(side="left", padx=(0, 6))

    def preview(self, prompt, payload, work, done):
        try:
            endpoint = chat_endpoint()
        except ValueError as exc:
            self.note.set(str(exc))
            return
        notice = (f"接收端  {endpoint.base}（{endpoint.model}）\n任务原文也会发送，请核对隐私。\n\n"
                  + json.dumps(payload, ensure_ascii=False, indent=2))
        dialog = self.services.show_text("确认发送内容", notice, parent=self.window)
        dialog.grab_set()

        def accept():
            dialog.destroy()
            self.submit(lambda _: work(lambda data: structured(endpoint, prompt, data)), done)

        ttk.Button(dialog, text="确认发送", command=accept).pack(side="right", padx=8, pady=6)
        ttk.Button(dialog, text="取消", command=dialog.destroy).pack(side="right")

    def propose(self):
        goal = self.goal.get().strip()
        if not 1 <= len(goal) <= 4000:
            self.note.set("请先填写 1 至 4000 字的任务。")
            return
        self.preview(agent.PLAN, {"goal": goal, "catalog": agent.TOOLS},
                     lambda ask: agent.plan(goal, ask), self.select)

    def summarize(self):
        report = self.result
        if not report or not report.payload()["evidence"]:
            self.note.set("请先完成至少一项具有有效证据的检查。")
            return
        self.preview(agent.SUMMARY, report.payload(), report.summarize,
                     lambda value: self.show_summary(report, value))

    def show_summary(self, report, value):
        self.display(value + "\n\n" + report.render())
        self.note.set("已结合上次报告生成分析，可按编号核对。")
