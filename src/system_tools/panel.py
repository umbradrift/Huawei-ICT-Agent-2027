"""Always show evidence before handing a system change to Windows or a bounded editor."""
import os
from pathlib import Path
from tkinter import filedialog, simpledialog, ttk

from ..assistant.panel import confirm, select_one
from ..everyday.panels import Panel
from ..windows_settings import open_page, require_windows
from . import TOOLS, diagnose, environment, locks, snapshot, thermal
from .report import changes

GUIDES = {
    "boot": "读取启动登记和最近的启动性能事件。先记下启动影响，再决定是否调整单个普通应用。",
    "battery": "查看电池容量比、放电与空闲策略。电源方案编辑器可预览、复核并恢复更改。",
    "thermal": "请维持同一负载，连续采集五轮本机 CPU 和 GPU 传感器，分析温升与频率变化。",
    "drivers": "读取本机驱动提供商、日期和版本。先保存系统快照，再通过可选更新或设备管理器处理。",
    "updates": "只读本机更新历史和系统版本。失败记录可按 KB 或错误码筛选，更新后请重新读取。",
    "associations": "查看浏览器、文档、图片和影音格式对应的默认程序。另可输入单个扩展名。",
    "locks": "选中一个本机普通文件，检查只读属性和系统报告的关联进程。不会读取正文或关闭应用。",
    "storage": "读取物理磁盘、USB 存储和本地卷。部分设备可能没有可靠性计数。目录扫描需另行选取。",
    "runtimes": "按当前进程 PATH 查找 Python、Java、Node 等候选程序，只读文件版本，不运行候选程序。"
                "清理仅限当前用户 PATH 完全相同的重复段，其他修改请在系统页面核实。",
    "snapshot": "点击「采集或复查」预览系统版本、电源、默认应用、启动登记、软件及驱动。"
                "仅在确认后保存本机快照。支持与当前采样或另一份历史快照对比，不能用来还原系统。",
}
PAGES = {
    "boot": [("启动应用", "startup")],
    "battery": [("应用耗电", "battery_usage")],
    "drivers": [("可选更新", "optional"), ("更新或回退驱动", "device")],
    "updates": [("更新历史", "history"), ("Windows 更新", "updates"), ("疑难解答", "troubleshoot")],
    "associations": [("设置默认应用", "browser")],
    "storage": [("存储设置", "storage")],
    "runtimes": [("高级设置与环境变量", "advanced")],
}
SYSTEM_FILES = {"device": "devmgmt.msc", "advanced": "SystemPropertiesAdvanced.exe"}


class SystemPanel(Panel):
    def __init__(self, parent, service, key):
        super().__init__(parent, service, TOOLS[key][0])
        self.key = key
        self.report = None
        self.overview = GUIDES[key]
        self.file = ""
        self.scope = None
        self.show(self.overview)
        self.list.configure(height=8)
        self.button("采集或复查", self.refresh)
        self.button("查看摘要与变化", lambda: self.show(self.overview))
        ttk.Label(self.line, text="筛选").pack(side="left", padx=3)
        self.query = ttk.Entry(self.line, width=18)
        self.query.pack(side="left")
        self.query.bind("<Return>", lambda _: self.call(self.filter))
        self.button("筛选结果", self.filter)
        self.button("显示全部", self.clear)
        ttk.Button(self.line, text="停止采集", command=self.stop.set).pack(side="right")
        self.bar()
        for label, target in PAGES.get(key, []):
            self.button(label, lambda label=label, target=target: self.handoff(label, target))
        if key == "associations":
            ttk.Label(self.line, text="附加扩展名").pack(side="left", padx=4)
            self.extension = ttk.Entry(self.line, width=12)
            self.extension.pack(side="left")
        if key == "drivers":
            self.button("查看官方来源", self.driver_link)
        if key == "locks":
            self.button("另选文件", lambda: self.refresh(True))
        if key == "battery":
            self.button("预览电池熄屏调整", self.power)
            self.button("电源设置与恢复", lambda: self.settings("电池供电自动睡眠"))
        if key == "boot":
            self.button("核对启动程序用途", lambda: self.settings("开机启动项"))
        if key == "storage":
            self.button("分析目录占用", self.disk)
        if key == "runtimes":
            self.editor = environment.PathSession(self.data/"settings.sqlite3", environment.UserPath())
            self.button("预览用户 PATH 去重", lambda: self.edit(self.editor.preview()))
            self.button("核对与恢复 PATH", self.restore_path)
        if key == "snapshot":
            self.store = snapshot.Snapshots(self.data/"system-snapshots.sqlite3")
            self.button("保存本次采样", self.save)
            self.button("历史与本次对比", self.compare_current)
            self.button("比较两份历史", self.compare_history)
            self.button("移除快照", self.remove)
        elif key in {"boot", "battery", "drivers", "updates", "associations"}:
            self.button("系统快照", lambda: SystemPanel(self.w, self.service, "snapshot"))

    def settings(self, goal):
        from ..settings_panel import SettingsPanel
        SettingsPanel(self.w, self.service, goal)

    def disk(self):
        from ..disk_panel import DiskPanel
        DiskPanel(self.w, self.service)

    def check(self):
        if self.stop.is_set():
            raise InterruptedError("已停止采集。")

    def refresh(self, choose=False):
        value = ""
        if self.key == "locks":
            value = self.file
            if not value or choose:
                value = filedialog.askopenfilename(parent=self.w, title="选择要核对占用的本机文件")
                if not value:
                    return
        if self.key == "associations":
            value = self.extension.get().strip().lower()
        readers = {
            "boot": diagnose.boot_report,
            "battery": diagnose.battery_report,
            "thermal": lambda: thermal.sample(self.check),
            "drivers": diagnose.driver_report,
            "updates": diagnose.update_report,
            "associations": lambda: diagnose.defaults_report(value),
            "locks": lambda: locks.inspect_file(value),
            "storage": diagnose.storage_report,
            "runtimes": environment.inspect_environment,
            "snapshot": lambda: snapshot.capture(self.check),
        }

        def work():
            result = readers[self.key]()
            self.check()
            return result

        def done(report):
            self.overview = report.summary()
            if self.report is not None and value == self.scope:
                delta = changes(self.report.state(), report.state())
                self.overview += "\n\n与上次同范围读取对比\n" + "\n".join(delta)
            if self.key == "locks":
                self.file = value
                self.overview = value+"\n"+self.overview
            self.scope, self.report = value, report
            self.clear()
            self.show(self.overview)
            self.status.set("选中一项查看详细信息。调整后请点击「采集或复查」核对结果。")
        self.run(work, done)

    def require(self):
        if self.report is None:
            raise ValueError("请先采集本机状态。")
        return self.report

    def clear(self):
        self.query.delete(0, "end")
        self.filter()

    def filter(self):
        term = self.query.get().strip().casefold()
        rows = [r for r in self.require().rows if term in r.line().casefold()]
        self.display(rows, lambda row: row.line())
        self.show(f"符合条件 {len(rows)} 项。选择一项查看详情。")

    def inspect(self):
        if self.list.curselection():
            self.show(self.selected().describe())

    def handoff(self, label, target):
        report = self.require()
        reading = self.selected().describe() if self.list.curselection() else report.summary()
        detail = f"{reading}\n\n将打开「{label}」。具体修改由你在系统界面执行。请记录原设置，完成后返回复查。"
        if not confirm(self.w, "核对本机信息与操作范围", detail):
            return
        if target in SYSTEM_FILES:
            require_windows()
            os.startfile(str(Path(os.environ.get("SystemRoot", r"C:\Windows"))/"System32"/SYSTEM_FILES[target]))
        else:
            open_page(target)
        self.status.set("已请求打开系统界面。尚未核实任何变更，请完成后复查。")

    def driver_link(self):
        import webbrowser
        row = self.selected()
        url = diagnose.driver_source(row.value.split(" · ", 1)[0])
        if confirm(self.w, "打开官方支持页", f"{row.name}\n{url}\n仅打开固定网页，不附加本机参数。"
                   "请手动核对设备型号和系统版本，笔记本优先核对整机厂商支持页。"):
            if not webbrowser.open(url, new=2):
                raise OSError("无法打开浏览器，请复制上方官方地址。")

    def power(self):
        from ..settings_power import PowerSession
        from ..windows_settings import NativePower
        if "供电" not in self.require().complete or not any(r.group == "供电" for r in self.report.rows):
            raise ValueError("未确认电池，请先读取电源状态。")
        minutes = simpledialog.askinteger("电池模式下熄屏", "空闲分钟数", minvalue=1, maxvalue=1440,
                                          initialvalue=5, parent=self.w)
        if minutes:
            session = PowerSession(self.data/"settings.sqlite3", NativePower())
            plan = session.preview("screen", "dc", minutes)
            if confirm(self.w, "核对电源方案", plan.describe()):
                session.apply(plan, confirmed=True)
                self.refresh()

    def edit(self, plan):
        if not confirm(self.w, "确认用户 PATH 变更", plan.describe()):
            self.editor.pending = None
            return

        def done(notified):
            message = "已写入并读回复核。请在新终端核对，当前进程 PATH 仍是启动时的值。"
            if not notified:
                message += "\n未确认系统通知成功，可能需要重新登录。"
            self.show(message)
        self.run(lambda: self.editor.apply(plan, confirmed=True), done)

    def restore_path(self):
        rows = self.editor.history()
        i = select_one(self.w, "按当前值核对恢复记录", [f"#{k} · {stamp} UTC · {state}" for k, stamp, state in rows])
        if i is not None:
            self.edit(self.editor.restore(rows[i][0]))

    def save(self):
        report = self.require()
        label = simpledialog.askstring("保存当前采样", "快照名称", parent=self.w)
        if label and confirm(self.w, "确认保存本机快照", report.summary()+
                             "\n保存上次采集的可比范围，含软件与设备名称和版本。不会保存完整路径或命令。"):
            key = self.store.save(label, report)
            self.show(f"已保存快照 #{key} · {label}。请在调整后重新采集，再与这份快照对比。")

    def choose(self, prompt):
        rows = self.store.history()
        labels = [f"#{key} · {stamp} UTC · {label} · {scopes}" for key, stamp, label, scopes in rows]
        i = select_one(self.w, prompt, labels)
        return rows[i][0] if i is not None else None

    def compare_current(self):
        report = self.require()
        key = self.choose("选择调整前的快照")
        if key:
            self.show(f"#{key} → 本次采样\n" + "\n".join(changes(self.store.read(key), report.state())))

    def compare_history(self):
        first = self.choose("选择调整前的快照")
        if first:
            second = self.choose("选择调整后的快照")
            if second:
                self.show(f"#{first} → #{second}\n" + "\n".join(self.store.compare(first, second)))

    def remove(self):
        key = self.choose("选择要移除的本机快照")
        if key and self.agree(f"永久移除本机快照 #{key}？不会更改 Windows 设置。"):
            self.store.remove(key)
            self.show("已移除快照。")
