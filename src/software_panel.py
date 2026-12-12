"""Software manager for the desktop host. No unreviewed task starts an installer."""
from datetime import datetime
import os
import tkinter as tk
from tkinter import messagebox, filedialog, ttk
from .everyday.software import prerequisites, capacity

from .desktop_forms import chat_endpoint, structured
from .software_advisor import PROMPT, advise
from .software_inventory import SoftwareLog, inventory, observations
from .software_packages import ACTIONS, RISKS, WinGet


class SoftwarePanel:
    def __init__(self, owner, services, question=""):
        self.service = services
        self.log = SoftwareLog(services.library.path.parent / "software.sqlite3")
        self.client = WinGet(self.log)
        self.apps, self.events, self.rows = [], [], []
        self.running = False
        w = self.window = tk.Toplevel(owner)
        w.title("软件安装与管理")
        w.geometry("1000x635")
        w.minsize(800, 480)
        w.protocol("WM_DELETE_WINDOW", self.close)
        top = self.bar(w)
        self.button(top, "扫描本机软件", self.scan)
        self.button(top, "同类和新增", self.compare)
        self.button(top, "变更记录", self.history)
        self.button(top, "系统应用设置", self.settings)
        self.button(top, "查残留", self.residue)
        self.button(top, "运行库检查", lambda: self.run("核对运行库…", prerequisites,
                                                 lambda text: self.show("运行库登记", text)))
        self.tabs = ttk.Notebook(w)
        self.tabs.pack(fill="both", expand=True, padx=12)
        local, catalog = ttk.Frame(self.tabs), ttk.Frame(self.tabs)
        self.tabs.add(local, text="本机清单")
        self.tabs.add(catalog, text="WinGet 软件包")
        line = self.bar(local)
        ttk.Label(line, text="筛选名称、用途或发布者").pack(side="left")
        self.filter = tk.StringVar(w)
        ttk.Entry(line, textvariable=self.filter).pack(side="left", fill="x", expand=True, padx=6)
        self.button(line, "登记信息", self.details)
        self.button(line, "按所选名称联网查包", self.lookup)
        self.local = self.table(local, [("应用", 228), ("版本", 112), ("发布者", 172), ("用途", 105),
                                        ("估算 MiB", 95), ("范围", 105)], "extended")
        self.filter.trace_add("write", lambda *_: self.render_local())
        self.local.bind("<Double-1>", lambda _: self.details())
        line = self.bar(catalog)
        self.query = ttk.Entry(line)
        self.query.pack(side="left", fill="x", expand=True, padx=4)
        self.query.bind("<Return>", lambda _: self.search())
        self.button(line, "联网搜索", self.search)
        self.button(line, "检查可用更新", self.upgrades)
        self.button(line, "查看版本", self.versions)
        line = self.bar(catalog, "bottom")
        ttk.Label(line, text="新安装版本（留空取当前版）").pack(side="left")
        self.version = ttk.Entry(line, width=16)
        self.version.pack(side="left", padx=4)
        self.custom = tk.BooleanVar(w, False)
        ttk.Checkbutton(line, text="选安装位置", variable=self.custom).pack(side="left")
        for key, label in ACTIONS.items():
            self.button(line, "预览" + label, lambda k=key: self.preview(k))
        self.catalog = self.table(catalog, [("名称", 245), ("精确 ID", 315), ("查询版本", 150), ("可更新到", 140)])
        self.catalog.bind("<<TreeviewSelect>>", lambda _: self.version.delete(0, "end"))
        self.note = tk.StringVar(w, "点击扫描，在本机保留两次完整清单。也可以直接搜索公开软件包。")
        ttk.Label(w, textvariable=self.note, wraplength=760, padding=(12, 6)).pack(anchor="w")
        row = self.bar(w)
        self.question = ttk.Entry(row)
        self.question.insert(0, question or "请比较选中的软件，哪些用途相似？")
        self.question.pack(side="left", fill="x", expand=True)
        self.button(row, "请 AI 帮忙", self.ai)

    @staticmethod
    def bar(parent, side="top"):
        frame = ttk.Frame(parent, padding=8)
        frame.pack(side=side, fill="x")
        return frame

    @staticmethod
    def button(row, text, callback):
        ttk.Button(row, text=text, command=callback).pack(side="left", padx=4)

    @staticmethod
    def table(parent, cols, mode="browse"):
        table = ttk.Treeview(parent, columns=[c for c, _ in cols], show="headings", selectmode=mode)
        for col, width in cols:
            table.heading(col, text=col)
            table.column(col, width=width)
        scroll = ttk.Scrollbar(parent, command=table.yview)
        scroll.pack(side="right", fill="y")
        table.configure(yscrollcommand=scroll.set)
        table.pack(fill="both", expand=True)
        return table

    def show(self, title, text):
        return self.service.show_text(title, text, parent=self.window)

    def close(self):
        if self.running:
            self.note.set("请等待当前任务结束。已启动的安装程序请在其窗口中操作。")
        else:
            self.window.destroy()

    def run(self, caption, work, done):
        if self.running or self.service.busy:
            self.note.set("请先等待当前任务结束。")
            return
        self.running = True
        self.note.set(caption)

        def guarded():
            try:
                return True, work()
            except Exception as exc:
                return False, str(exc)

        def complete(result):
            self.running = False
            if result[0]:
                self.note.set("查询完成。")
                done(result[1])
            else:
                self.note.set(result[1])
                messagebox.showwarning("软件管理", result[1], parent=self.window)
        self.service.submit(guarded, complete)

    def scan(self):
        def work():
            apps, skipped = inventory()
            return apps, skipped, self.log.record(apps, skipped)

        def done(result):
            self.apps, skipped, self.events = result
            self.filter.set("")
            self.tabs.select(0)
            self.note.set(f"列出 {len(self.apps)} 个登记项。" + (
                f"跳过 {skipped} 项或清单为空，未更新基线。" if skipped or not self.apps else
                f"与上次相比有 {len(self.events)} 项变化。首次扫描仅建立基线。"))
        self.run("读取本机软件登记信息…", work, done)

    def render_local(self):
        self.local.delete(*self.local.get_children())
        query = self.filter.get().strip().casefold()
        for i, a in enumerate(self.apps):
            if query in f"{a.name} {a.group} {a.publisher}".casefold():
                self.local.insert("", "end", iid=str(i), values=(a.name, a.version, a.publisher, a.group,
                                  f"{a.size_kb/1024:.1f}" if a.size_kb else "未知", a.scope))

    def selected(self):
        return [self.apps[int(i)] for i in self.local.selection()]

    def details(self):
        if len(self.selected()) != 1:
            self.note.set("请选择一个本机应用。")
            return
        app = self.selected()[0]
        self.show("本机登记信息", f"{app.name}  {app.version}\n发布者  {app.publisher}\n"
                  f"安装目录  {app.location or '未登记'}\n登记日期  {app.date or '未知'}（可能为维护日期）")

    def compare(self):
        if not self.apps:
            self.note.set("请先扫描本机软件。")
            return
        self.show("同类用途与新增线索", observations(self.apps, self.events))

    def history(self):
        self.show("本机变更记录", "\n\n".join(
            f"{datetime.fromtimestamp(stamp):%Y-%m-%d %H:%M}  {kind}  {item}\n{result}"
            for stamp, kind, item, result in self.log.history()) or "还没有变更记录。")

    def residue(self):
        from .everyday.panels import Maintenance
        selected = self.selected()
        name = selected[0].name if len(selected) == 1 else ""
        Maintenance(self.window, self.service, "residue", name)

    def settings(self):
        if os.name == "nt":
            try:
                os.startfile("ms-settings:appsfeatures")
                return
            except OSError:
                pass
        self.note.set("请在 Windows 设置中打开「应用 → 已安装的应用」。")

    def lookup(self):
        if len(self.selected()) != 1:
            self.note.set("请选择一个本机应用。")
            return
        name = self.selected()[0].name
        self.tabs.select(1)
        self.query.delete(0, "end")
        self.query.insert(0, name)
        if messagebox.askyesno("查询软件包", f"通过 WinGet 搜索「{name}」？\n同名结果请核对发布者和 ID。",
                               parent=self.window):
            self.search()

    def render(self, rows):
        self.rows = rows
        self.tabs.select(1)
        self.catalog.delete(*self.catalog.get_children())
        self.version.delete(0, "end")
        for i, p in enumerate(rows):
            self.catalog.insert("", "end", iid=str(i), values=(p.name, p.id, p.version, p.available))
        self.note.set(f"显示 {len(rows)} 个可识别结果。搜索显示软件源版本，检查更新显示已装版本。"
                      "请核对精确 ID，无法匹配时使用系统应用设置。")

    def search(self):
        term = self.query.get().strip()
        self.run("查询默认 WinGet 源…", lambda: self.client.search(term), self.render)

    def upgrades(self):
        self.run("查询可更新的软件…", self.client.upgrades, self.render)

    def package(self):
        picked = self.catalog.selection()
        if picked:
            return self.rows[int(picked[0])]
        self.note.set("请先搜索并选中一个软件包。")

    def versions(self):
        item = self.package()
        if item:
            self.run("读取可选版本…", lambda: self.client.versions(item.id),
                     lambda text: self.show("可选版本 · " + item.id, text))

    def preview(self, action, item=None, advice=""):
        item = item or self.package()
        if not item:
            return
        version = self.version.get().strip() if action == "install" and not advice else ""
        parent = ""
        if action == "install" and self.custom.get():
            parent = filedialog.askdirectory(parent=self.window, title="选择安装父目录，将追加软件 ID", mustexist=True)
            if not parent:
                return

        def prepare():
            plan = self.client.preview(action, item.id, version, parent=parent)
            text = ""
            if action == "install":
                text = capacity(plan.location)
                try:
                    text += "\n" + prerequisites(plan.details)
                except OSError:
                    text += "\n无法读取本机运行库。"
            return plan, text

        self.run("核对来源、安装状态和目标版本…", prepare, lambda result: self.review(result[0], advice, result[1]))

    def review(self, plan, advice, preflight=""):
        label = ACTIONS[plan.action]
        item = plan.package
        summary = (f"{label}  {item.name}\nID  {item.id} · winget\n"
                   f"当前  {plan.current or '未列出'}   目标  {'移除' if plan.action == 'uninstall' else plan.target}\n"
                   f"{RISKS[plan.action]}\n请检查名称、版本和来源，系统弹窗由你决定。")
        if preflight:
            summary += "\n\n" + preflight
        if advice:
            summary += "\n\nAI 建议（仅供参考）\n" + advice
        dialog = self.show("确认前预览 · " + label, summary + "\n\n软件源信息\n" + (plan.details or "按已装 ID 与版本卸载。"))
        dialog.grab_set()

        def execute():
            if self.service.busy or self.running:
                return
            dialog.destroy()
            self.run("正在复核，请留意安装程序和系统提示…",
                     lambda: self.client.apply(plan, confirmed=True), finish)

        def finish(result):
            self.render([])
            self.note.set(result + " 请重新扫描本机软件，以更新变更记录。")
            self.show(label + "结果 · " + item.id, result)

        line = self.bar(dialog)
        self.button(line, "取消", dialog.destroy)
        self.button(line, f"确认{label} {item.id}", execute)
        dialog.bind("<Escape>", lambda _: dialog.destroy())

    def ai(self):
        if self.running or self.service.busy:
            return
        question = self.question.get().strip()[:1000]
        selected = self.selected() if self.tabs.index("current") == 0 else []
        candidates = self.rows[:20] if self.tabs.index("current") == 1 else []
        if len(selected) > 10:
            self.note.set("一次最多选择 10 个应用。")
            return
        try:
            endpoint = chat_endpoint()
        except ValueError as exc:
            self.note.set(str(exc))
            return
        if not messagebox.askyesno("软件顾问授权",
            f"向 {endpoint.base} 发送问题、当前所选 {len(selected)} 项本机软件的名称、版本、用途和发布者，"
            f"以及 {len(candidates)} 项公开候选。允许模型通过 WinGet 搜索一次公开软件名并获取最多 20 条结果。"
            "不会自动附加路径或整份清单。操作需要另行确认。", parent=self.window):
            return

        def done(out):
            answer, rows, choice = out
            if rows:
                self.render(rows)
            if choice:
                action, i = choice
                self.catalog.selection_set(str(i))
                self.catalog.see(str(i))
                self.preview(action, rows[i], answer)
            else:
                self.show("软件顾问 · 未改变系统", answer)

        self.run("分析软件需求…", lambda: advise(question, selected, candidates,
                 lambda data: structured(endpoint, PROMPT, data), self.client.search,
                 self.service.reviews.reviewer(endpoint)), done)
