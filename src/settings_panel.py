"""Desktop settings assistant: inspect, preview, confirm, verify and restore."""
from datetime import datetime
import json
import re
import sqlite3
import tkinter as tk
from tkinter import messagebox, ttk
from tkinter.scrolledtext import ScrolledText

from . import windows_settings as native
from .operator_panel import OperatorPanel
from .desktop_forms import chat_endpoint, structured
from .settings_power import LABELS, SUPPLIES, PowerSession
from .settings_workflow import (GUIDES, PROMPT, STARTUP_PROMPT, TOPICS, Suggestion, advise,
                                power_text, startup_advice, startup_text, suggest)

ERRORS = (OSError, ValueError, sqlite3.Error)


class SettingsPanel:
    def __init__(self, owner, services, question=""):
        self.service = services
        self.power = None
        self.previous = {}
        self.running = False
        w = self.window = tk.Toplevel(owner)
        w.title("Windows 系统设置助手")
        w.geometry("995x705")
        w.minsize(800, 590)
        w.protocol("WM_DELETE_WINDOW", self.close)
        row = self.bar(w)
        self.question = ttk.Entry(row)
        self.question.insert(0, re.sub(r"^/settings\s*", "", question, flags=re.I))
        self.question.pack(side="left", fill="x", expand=True, padx=5)
        self.button(row, "按描述选择", lambda: self.choose(suggest(self.question.get())))
        self.button(row, "请 AI 分析", self.ai)
        self.button(row, "桌面协助", self.assist)
        row = self.bar(w)
        self.topic = ttk.Combobox(row, values=list(TOPICS.values()), state="readonly", width=18)
        self.topic.pack(side="left", padx=5)
        self.topic.bind("<<ComboboxSelected>>", lambda _: self.choose(Suggestion(self.key())))
        self.button(row, "读取并对比", self.inspect)
        self.button(row, "打开系统设置页", self.page)
        self.button(row, "变更记录与恢复", self.history)
        self.startup_button = self.button(row, "选启动项分析", self.startup_analysis)
        self.note = tk.StringVar(w)
        ttk.Label(w, textvariable=self.note, wraplength=745, padding=(14, 6)).pack(anchor="w")
        self.options = self.bar(w)
        self.supply = ttk.Combobox(self.options, values=list(SUPPLIES.values()), state="readonly", width=12)
        self.supply.pack(side="left", padx=6)
        ttk.Label(self.options, text="空闲分钟（0 表示从不）").pack(side="left")
        self.minutes = ttk.Entry(self.options, width=7)
        self.minutes.pack(side="left", padx=5)
        self.apply_button = self.button(self.options, "预览调整", self.preview)
        self.canvas = tk.Canvas(w, height=134, background="#f2f5fa", highlightthickness=0)
        self.output = ScrolledText(w, wrap="word", height=10, padx=12, pady=10)
        self.output.pack(fill="both", expand=True, padx=12, pady=8)
        self.choose(suggest(self.question.get()))

    def key(self):
        n = self.topic.current()
        return list(TOPICS)[n] if n >= 0 else ""

    @staticmethod
    def bar(parent):
        row = ttk.Frame(parent, padding=(10, 5))
        row.pack(fill="x")
        return row

    @staticmethod
    def button(row, title, fn):
        button = ttk.Button(row, text=title, command=fn)
        button.pack(side="left", padx=4)
        return button

    def close(self):
        if self.running:
            self.note.set("请等待当前步骤结束。")
        else:
            self.window.destroy()

    def session(self):
        if not self.power:
            self.power = PowerSession(self.service.library.path.with_name("settings.sqlite3"), native.NativePower())
        return self.power

    def display(self, text):
        self.output.configure(state="normal")
        self.output.delete("1.0", "end")
        self.output.insert("1.0", text)
        self.output.configure(state="disabled")

    def choose(self, suggestion):
        key = suggestion.topic
        self.topic.set(TOPICS.get(key, ""))
        self.startup_button.configure(state="normal" if key == "startup" else "disabled")
        self.canvas.pack_forget()
        self.supply.configure(state="readonly")
        self.supply.set(SUPPLIES[suggestion.supply])
        self.minutes.configure(state="normal")
        self.minutes.delete(0, "end")
        if suggestion.minutes is not None:
            self.minutes.insert(0, str(suggestion.minutes))
        if key == "lid":
            self.supply.configure(state="disabled")
            self.minutes.configure(state="disabled")
        if key in LABELS:
            self.options.pack_forget()
            self.options.pack(before=self.output, fill="x")
        else:
            self.options.pack_forget()
        self.note.set(GUIDES.get(key, "输入需求或从下拉菜单选择一项。例如「接电时 15 分钟后熄屏」。"))
        hint = ("点击「读取并对比」查看本机现状。再次读取可比较本窗口的上次结果。"
                if key in (*LABELS, "browser", "startup", "display") else
                "此项请在 Windows 设置页中操作和验证。" if key else
                "支持合盖、睡眠、熄屏、启动项、默认浏览器、游戏免打扰、多显示器、声音和蓝牙。")
        self.display((suggestion.reason + "\n\n" if suggestion.reason else "") + hint)

    def assist(self):
        goal = self.question.get().strip() or self.topic.get()
        OperatorPanel(self.window, self.service, f"在我绑定的设置窗口查找相关选项，找到后停下让我确认。需求为 {goal}")

    def page(self):
        if not self.key():
            self.note.set("请先选择设置。")
            return
        try:
            native.open_page(self.key())
        except OSError as exc:
            self.display(f"无法打开此版本的 Windows 设置页，请在系统设置中搜索相应选项。\n{exc}")

    def inspect(self):
        key = self.key()
        if not key:
            self.note.set("请先选择设置。")
            return
        try:
            if key in LABELS:
                result = power_text(self.session().api)
            elif key == "startup":
                result = startup_text(native.startup())
            elif key == "browser":
                pairs = native.browsers()
                result = "\n".join(f"{k.upper()}   {v}" for k, v in pairs.items())
                if len(set(pairs.values())) > 1:
                    result += "\n两个协议的查询结果不同，请分别核对。"
            elif key == "display":
                rects = native.monitors()
                self.draw(rects)
                result = "按虚拟桌面坐标绘制，图中字母不对应 Windows 编号。复制模式可能只显示一个区域。\n"
                result += "\n".join(f"{chr(65+i)}   左上角 ({l}, {t})    范围 {r-l} × {b-t}"
                                    for i, (l, t, r, b) in enumerate(rects))
            else:
                self.display("此项只提供系统页引导。请点击「打开系统设置页」，按上方说明核对。")
                return
        except ERRORS as exc:
            self.display(f"未能读取此项，请使用系统设置页核对。\n{exc}")
            return
        last = self.previous.get(key)
        self.previous[key] = result
        if last is None:
            self.display("本次读取\n\n" + result)
        elif result == last:
            self.display("可读信息与上次相同。\n\n" + result)
        else:
            self.display("本次读取\n\n" + result + "\n\n上次读取\n\n" + last)

    def draw(self, rects):
        self.canvas.pack(before=self.output, fill="x", padx=12)
        self.canvas.delete("all")
        width = max(540, self.window.winfo_width()-32)
        left, top = min(r[0] for r in rects), min(r[1] for r in rects)
        dx, dy = max(r[2] for r in rects)-left, max(r[3] for r in rects)-top
        scale = min((width-20)/dx, 116/dy)
        for i, (l, t, r, b) in enumerate(rects):
            x, y = (width-dx*scale)/2 + (l-left)*scale, (134-dy*scale)/2 + (t-top)*scale
            w, h = (r-l)*scale, (b-t)*scale
            self.canvas.create_rectangle(x, y, x+w, y+h, fill="#234c76" if l == t == 0 else "#427e94",
                                         outline="white", width=2)
            self.canvas.create_text(x+w/2, y+h/2, text=chr(65+i), fill="white", font=("Segoe UI", 13))

    def preview(self):
        if self.running:
            return
        key = self.key()
        try:
            minutes = None if key == "lid" else int(self.minutes.get().strip())
            supply = list(SUPPLIES)[self.supply.current()]
            self.confirm(self.session().preview(key, supply, minutes))
        except ERRORS as exc:
            self.display(str(exc) if self.minutes.get().strip().isdecimal() or key == "lid"
                         else "请输入整数分钟。接通电源时可用 0 表示从不。")

    def confirm(self, plan):
        if not messagebox.askyesno("请核对电源设置", plan.describe(), parent=self.window, default="no"):
            self.power.pending = None
            self.display("已取消，未写入设置。")
            return
        try:
            row = self.power.apply(plan, confirmed=True)
            self.display(f"记录 #{row} · 已写入并复核方案数值。请按实际使用情况验证效果。\n\n" + plan.describe())
        except ERRORS as exc:
            self.display(f"未能确认完成，请检查变更记录与当前系统设置。\n{exc}")

    def history(self):
        if self.running:
            return
        try:
            records = self.session().history()
        except ERRORS as exc:
            self.display(str(exc))
            return
        dialog = tk.Toplevel(self.window)
        dialog.title("最近 100 条电源记录 · 仅恢复未被改动的原设置")
        table = ttk.Treeview(dialog, columns=("time", "topic", "status"), show="headings", selectmode="browse")
        for key, label, width in (("time", "时间", 160), ("topic", "操作", 330), ("status", "状态", 115)):
            table.heading(key, text=label)
            table.column(key, width=width)
        scroll = ttk.Scrollbar(dialog, command=table.yview)
        scroll.pack(side="right", fill="y")
        table.configure(yscrollcommand=scroll.set)
        table.pack(fill="both", expand=True)
        for row, stamp, raw, status in records:
            try:
                d = json.loads(raw)
                title = ("恢复 " if d["undo"] else "") + SUPPLIES[d["supply"]] + " · " + "、".join(
                    LABELS[i["key"]] for i in d["items"])
            except (ValueError, TypeError, KeyError):
                title = "记录不可读"
            table.insert("", "end", iid=str(row), values=(datetime.fromtimestamp(stamp).strftime("%Y-%m-%d %H:%M"),
                                                          title, status))

        def undo():
            selected = table.selection()
            if not selected or self.running:
                return
            try:
                plan = self.session().restore(int(selected[0]))
            except ERRORS as exc:
                messagebox.showwarning("无法恢复", str(exc), parent=dialog)
                return
            dialog.destroy()
            self.confirm(plan)

        self.button(self.bar(dialog), "预览恢复所选原始修改", undo)

    def startup_analysis(self):
        if self.running or self.service.busy:
            return
        try:
            endpoint = chat_endpoint()
            rows, skipped = native.startup()
        except ERRORS as exc:
            self.display(str(exc))
            return
        if not rows:
            self.display(startup_text((rows, skipped)))
            return
        dialog = tk.Toplevel(self.window)
        dialog.title("选择启动项 · 按住 Ctrl 可多选")
        ttk.Label(dialog, text="只将所选登记名交给模型解释，最多 10 项。", padding=8).pack()
        box = tk.Listbox(dialog, width=70, height=15, selectmode="extended", exportselection=False)
        for name, source in rows:
            box.insert("end", f"{name}    ·    {source}")
        box.pack(fill="both", expand=True, padx=10)

        def send():
            if self.running or self.service.busy:
                return
            names = [rows[i][0] for i in box.curselection()]
            if not 1 <= len(names) <= 10:
                messagebox.showwarning("选择启动项", "请选中 1 至 10 项。", parent=dialog)
                return
            if not messagebox.askyesno("授权发送所选名称", f"接收端 {endpoint.base}\n\n" + "\n".join(names),
                                       parent=dialog, default="no"):
                return
            dialog.destroy()
            self.running = True

            def work():
                try:
                    return startup_advice(names, lambda data: structured(endpoint, STARTUP_PROMPT, data))
                except Exception as exc:
                    return str(exc)

            def done(text):
                self.running = False
                self.service.show_text("启动项分析", text, parent=self.window)
            self.service.submit(work, done)

        self.button(self.bar(dialog), "预览发送名单", send)

    def ai(self):
        text = self.question.get().strip()[:1000]
        if not text or self.running or self.service.busy:
            self.note.set("请输入需求并等待当前任务完成。")
            return
        try:
            endpoint = chat_endpoint()
        except ValueError as exc:
            self.display(str(exc))
            return
        if not messagebox.askyesno("授权分析", f"向 {endpoint.base} 发送这段需求和功能目录。"
                                   f"不会附加本机清单或设置。风险审查如拒绝，可附加建议。\n\n{text}",
                                   parent=self.window, default="no"):
            return
        self.running = True
        self.display("正在分析需求…")

        def work():
            try:
                return advise(text, lambda d: structured(endpoint, PROMPT, d), self.service.reviews.reviewer(endpoint))
            except Exception as exc:
                return Suggestion("", reason=str(exc))

        def done(result):
            self.running = False
            self.choose(result)
        self.service.submit(work, done)
