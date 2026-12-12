"""User-initiated computer troubleshooting and same-scope retests."""
import json
import os
from pathlib import Path
import re
import sqlite3
import tkinter as tk
from tkinter import messagebox, ttk
from tkinter.scrolledtext import ScrolledText

from .desktop_forms import chat_endpoint, structured
from .diagnostics import MODES, PROMPT, Scope, advise, collect, draft, earlier, route
from .disk_panel import DiskPanel
from .screenshot_assistant import Endpoint, configured_memory
from .software_panel import SoftwarePanel
from .windows_diagnostics import probe


class DiagnosticPanel:
    def __init__(self, owner, services, question=""):
        self.service = services
        self.report = None
        self.running = False
        self.symptom = ""
        self.db = services.library.path.with_name("software.sqlite3")
        w = self.window = tk.Toplevel(owner)
        w.title("电脑故障诊断")
        w.geometry("970x680")
        w.minsize(790, 570)
        w.protocol("WM_DELETE_WINDOW", self.close)
        top = self.row()
        ttk.Label(top, text="症状").pack(side="left")
        self.question = ttk.Entry(top)
        self.question.pack(side="left", expand=True, fill="x", padx=8)
        self.question.insert(0, re.sub(r"^/(diag|diagnose)\s*", "", question, flags=re.I))
        self.button(top, "按描述选范围", self.suggest)
        line = self.row()
        self.mode = ttk.Combobox(line, values=list(MODES.values()), state="readonly", width=17)
        self.mode.pack(side="left")
        self.mode.bind("<<ComboboxSelected>>", lambda _: self.options())
        ttk.Label(line, text="程序名（可空）").pack(side="left", padx=(12, 4))
        self.target = ttk.Entry(line, width=21)
        self.target.pack(side="left")
        self.online = tk.BooleanVar(w, False)
        self.web = ttk.Checkbutton(line, text="允许 DNS 和 HTTPS 测试 www.microsoft.com", variable=self.online)
        self.web.pack(side="left", padx=10)
        actions = self.row()
        self.button(actions, "开始只读排查", lambda: self.start(False))
        self.button(actions, "原范围复查", lambda: self.start(True))
        self.button(actions, "请 AI 分析", self.ai)
        self.button(actions, "查看以往诊断", self.history)
        self.button(actions, "修复与恢复", self.repair)
        self.note = tk.StringVar(w, "程序名示例 example.exe。未勾选联网测试时只读本机信息。")
        ttk.Label(w, textvariable=self.note, wraplength=740, padding=(12, 4)).pack(anchor="w")
        bottom = self.row("bottom")
        self.button(bottom, "软件管理", lambda: SoftwarePanel(w, services))
        self.button(bottom, "磁盘空间", lambda: DiskPanel(w, services))
        self.button(bottom, "网络设置", lambda: self.open_system("network"))
        self.button(bottom, "设备管理器", lambda: self.open_system("device"))
        outcome = self.row("bottom")
        ttk.Label(outcome, text="实际尝试和结果").pack(side="left")
        self.outcome = ttk.Entry(outcome)
        self.outcome.pack(side="left", fill="x", expand=True, padx=6)
        self.button(outcome, "预览并保存记忆", self.remember)
        self.output = ScrolledText(w, wrap="word", padx=12, pady=10, height=14)
        self.output.pack(fill="both", expand=True, padx=12, pady=6)
        self.display("先选范围，再点击「开始只读排查」。\n\n"
                     "软件问题会读取近 24 小时最多 100 条应用崩溃事件和本机软件变化。"
                     "填入程序文件名可以过滤无关事件。\n\n"
                     "网络排查默认只看系统连接状态。综合排查还会检查设备状态、系统盘和资源占用。\n\n"
                     "尝试一个调整后点击「原范围复查」，再记录症状是否仍出现。")
        self.suggest()

    def row(self, side="top"):
        line = ttk.Frame(self.window, padding=(10, 6))
        line.pack(side=side, fill="x")
        return line

    @staticmethod
    def button(parent, text, callback):
        ttk.Button(parent, text=text, command=callback).pack(side="left", padx=4)

    def display(self, text):
        self.output.configure(state="normal")
        self.output.delete("1.0", "end")
        self.output.insert("1.0", text)
        self.output.configure(state="disabled")

    def suggest(self):
        q = self.question.get()
        self.mode.set(MODES[route(q) or "general"])
        self.options()
        match = re.search(r"[a-zA-Z0-9_.+-]+\.exe", q, re.I)
        if match and not self.target.get() and self.target.instate(["!disabled"]):
            self.target.insert(0, match.group())

    def options(self):
        mode = list(MODES)[self.mode.current()]
        self.target.configure(state="normal" if mode in ("general", "app") else "disabled")
        if mode not in ("general", "network"):
            self.online.set(False)
            self.web.configure(state="disabled")
        else:
            self.web.configure(state="normal")

    def scope(self):
        mode = list(MODES)[self.mode.current()]
        target = self.target.get().strip().lower() if mode in ("general", "app") else ""
        return Scope(mode, target, self.online.get())

    def close(self):
        if self.running:
            self.note.set("请等待当前检查结束。")
        else:
            self.window.destroy()

    def run(self, work, done):
        if self.running or self.service.busy:
            self.note.set("请等待当前任务完成。")
            return
        self.running = True
        self.note.set("处理中，请稍候…")

        def guarded():
            try:
                return True, work()
            except Exception as exc:
                return False, str(exc)

        def finish(result):
            self.running = False
            if result[0]:
                done(result[1])
            else:
                self.note.set("任务未完成。")
                messagebox.showwarning("电脑诊断", result[1], parent=self.window)
        self.service.submit(guarded, finish)

    def start(self, retest):
        previous = self.report if retest else None
        try:
            scope = self.scope()
        except ValueError as exc:
            self.note.set(str(exc))
            return
        question = self.question.get().strip()
        if retest and (not previous or previous.scope != scope or question != self.symptom):
            self.note.set("请先开始排查。复查时保持原症状、范围、程序名及联网选项不变。")
            return

        def done(report):
            self.report = report
            self.symptom = question
            if not retest:
                self.outcome.delete(0, "end")
            from .everyday.software import repair_plan
            self.display(report.render()+"\n\n建议先尝试一项\n"+repair_plan(report))
            self.note.set("报告已生成。请按症状核对线索，手动尝试一个调整后再复查。")
        self.run(lambda: collect(scope, probe, self.db, previous), done)

    def ai(self):
        report = self.report
        if not report or self.running or self.service.busy:
            self.note.set("请先完成排查。")
            return
        try:
            endpoint = chat_endpoint()
        except ValueError as exc:
            self.note.set(str(exc))
            return
        question = self.symptom
        preview = self.service.show_text("仅发送以下内容到 " + endpoint.base,
                                         json.dumps(report.payload(question), ensure_ascii=False, indent=2),
                                         parent=self.window)
        preview.grab_set()

        def send():
            preview.destroy()
            self.run(lambda: advise(report, question, lambda data: structured(endpoint, PROMPT, data)),
                     self.explain)
        self.button(preview, "同意发送并分析", send)
        self.button(preview, "取消", preview.destroy)

    def explain(self, text):
        self.note.set("AI 已给出建议，没有执行系统操作。")
        self.service.show_text("故障分析 · 仅供核对", text, parent=self.window)

    def repair(self):
        from .everyday.panels import Maintenance
        Maintenance(self.window, self.service, "repair", self.question.get())

    def history(self):
        try:
            rows = earlier(self.service.memory_path, self.scope())
        except (ValueError, sqlite3.Error) as exc:
            self.note.set(f"无法读取本机诊断记忆。{exc}")
            return
        self.service.show_text("同类诊断 · 仅本机查看", "\n\n".join(rows) or "当前范围和程序没有已保存的诊断。",
                               parent=self.window)

    def remember(self):
        report, outcome = self.report, self.outcome.get().strip()
        if not report or not outcome or self.running or self.service.busy:
            self.note.set("请等待检查完成，并填写实际尝试和结果。")
            return
        try:
            endpoint = Endpoint.configured("ICT_EMBEDDING")
        except ValueError as exc:
            self.note.set(str(exc))
            return
        memory = draft(report, self.symptom, outcome)

        def save():
            configured_memory(self.service.memory_path, endpoint).save(memory)
            return memory.id
        self.service.review_memory(memory.title, memory.detail, endpoint, save, parent=self.window)

    def open_system(self, key):
        if os.name == "nt":
            try:
                target = ("ms-settings:network-status" if key == "network" else
                          str(Path(os.environ.get("SystemRoot", r"C:\Windows")) / "System32/devmgmt.msc"))
                os.startfile(target)
                return
            except OSError:
                pass
        self.note.set("无法打开，请在 Windows 中查找网络设置或设备管理器。")
