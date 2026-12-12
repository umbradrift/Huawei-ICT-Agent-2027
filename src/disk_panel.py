"""Windows space manager. Scanning and suggestions never mutate scanned files."""
from datetime import datetime
from pathlib import Path
import shutil
from threading import Event
import tkinter as tk
from tkinter import filedialog, messagebox, simpledialog, ttk

from .desktop_forms import chat_endpoint, structured
from .disk_advisor import PROMPT, advise
from .disk_space import CATEGORIES, checked, scan, size
from .disk_store import SpaceStore, protect_memory
from .file_agent import windows_action
from .software_inventory import SoftwareLog, attach_software


def stamp(timestamp):
    return datetime.fromtimestamp(timestamp).strftime("%Y-%m-%d %H:%M")


def overview(report):
    lines = [f"所选范围  {report.root}", f"已统计 {report.files:,} 个非空文件，共 {size(report.logical)}（逻辑大小）",
             "目录按前几层分组，硬链接只计算一次。分组之和不等于整盘已用空间。"]
    if report.skipped:
        lines.extend(["", "扫描说明"] + [f"{k}  {v:,}" for k, v in report.skipped.items()])
    trend = report.trend
    lines.extend(["", "空间变化"])
    if trend:
        lines.extend([f"对比 {stamp(trend['since'])}，扫描范围变化 {size(trend['growth'])}，"
                      f"整盘可用空间变化 {size(trend['free_change'])}。",
                      *[f"+{size(n)}    {p}" for p, n in trend["increases"]]])
        if trend["partial"]:
            lines.append("有目录不可读，变化仅供参考。")
    else:
        lines.append("扫描达到上限，本次不记入历史。" if report.truncated else "首次扫描建立基线。下次选择同一目录可对比增长。")
    if "days_left" in trend:
        lines.append(f"近 30 天有 {trend['samples']} 次记录。按首尾整盘可用空间日均下降 "
                     f"{size(trend['daily'])} 粗估，约 {trend['days_left']:.1f} 天用完，实际速度可能变化。")
    else:
        lines.append("预测需要近 30 天至少 3 次记录、跨度至少 2 天且整盘可用空间净下降。")
    lines.extend(["", "占用分类"] + [f"{size(n)}    {CATEGORIES[k]}" for k, n in report.categories.most_common() if n])
    lines.extend(["", "占用最大的目录组"] + [f"{size(n)}    {p}" for p, n in report.folders.most_common(25)])
    if report.clues:
        lines.extend(["", "应用及游戏数据 · 请核对安装状态"])
        lines.extend(f"{size(n)}    {p}    {why}" for p, n, why in report.clues[:10])
    return "\n".join(lines)


class DiskPanel:
    def __init__(self, owner, services, question=""):
        self.service = services
        self.store = SpaceStore(services.library.path.parent / "space.sqlite3")
        self.report = None
        self.receipts = []
        self.running = False
        self.cancel = Event()
        w = self.window = tk.Toplevel(owner)
        w.title("磁盘空间助手")
        w.geometry("960x640")
        w.minsize(760, 480)
        w.protocol("WM_DELETE_WINDOW", self.close)
        top = ttk.Frame(w, padding=10)
        top.pack(fill="x")
        ttk.Button(top, text="选择磁盘或文件夹", command=self.choose).pack(side="left")
        ttk.Button(top, text="重新扫描", command=lambda: self.start(self.report.root) if self.report else self.choose()).pack(side="left", padx=6)
        ttk.Button(top, text="取消扫描", command=self.cancel.set).pack(side="left")
        self.duplicates, self.memory = tk.BooleanVar(w), tk.BooleanVar(w)
        ttk.Checkbutton(top, text="读取下载包以核验重复", variable=self.duplicates).pack(side="left", padx=10)
        ttk.Checkbutton(top, text="本机读取记忆，保护同名文件", variable=self.memory).pack(side="left")
        self.capacity = tk.StringVar(w, "请选择盘符或文件夹。扫描仅在本机进行，勾选项在下次扫描生效。")
        ttk.Label(w, textvariable=self.capacity, padding=(12, 4)).pack(anchor="w")
        self.bar = ttk.Progressbar(w, maximum=100)
        self.bar.pack(fill="x", padx=12, pady=4)
        self.tabs = ttk.Notebook(w)
        self.tabs.pack(fill="both", expand=True, padx=12, pady=6)
        self.summary = tk.Text(self.tabs, wrap="word", padx=12, pady=10, height=12, state="disabled")
        self.tabs.add(self.summary, text="占用与增长")
        self.large = self.table("大文件", [("大小",105), ("分类",155), ("相对路径",540)],
                                [("定位所选文件", self.locate), ("迁出单个视频或压缩包", self.transfer)])
        self.pick = self.table("待核对", [("文件大小",95), ("磁盘估算",95), ("路径",300), ("候选原因",365)],
                               [("选择旧临时项", self.select_temp), ("预览并暂存所选", self.stage)])
        self.holds = self.table("暂存与恢复", [("暂存时间",150), ("大小",100), ("原路径",320), ("保留副本",300)],
                                [("恢复所选", lambda: self.finish(False)), ("永久清除所选暂存项", lambda: self.finish(True))])
        self.large.bind("<Double-1>", self.details)
        self.note = tk.StringVar(w, "暂存不释放空间。需要恢复时，重新选择相同扫描目录。")
        ttk.Label(w, textvariable=self.note, wraplength=820, padding=(12, 4)).pack(anchor="w")
        row = ttk.Frame(w, padding=10)
        row.pack(fill="x")
        self.question = ttk.Entry(row)
        self.question.insert(0, question or "空间主要被什么占用了？怎样腾出空间？")
        self.question.pack(side="left", fill="x", expand=True)
        ttk.Button(row, text="请 AI 分析", command=self.advice).pack(side="right", padx=8)

    def table(self, title, columns, actions):
        frame = ttk.Frame(self.tabs)
        self.tabs.add(frame, text=title)
        buttons = ttk.Frame(frame)
        buttons.pack(side="bottom", fill="x", pady=5)
        for label, callback in actions:
            ttk.Button(buttons, text=label, command=callback).pack(side="left", padx=6)
        table = ttk.Treeview(frame, columns=[c for c, _ in columns], show="headings", height=10)
        for key, width in columns:
            table.heading(key, text=key)
            table.column(key, width=width)
        scroll = ttk.Scrollbar(frame, command=table.yview)
        scroll.pack(side="right", fill="y")
        table.configure(yscrollcommand=scroll.set)
        table.pack(fill="both", expand=True)
        return table

    def close(self):
        if self.running:
            self.cancel.set()
            self.note.set("请等待当前步骤结束。扫描可以取消，已确认的文件操作需等待结果。")
        else:
            self.window.destroy()

    def run(self, text, work, done):
        if self.running or self.service.busy:
            return
        self.running = True
        self.cancel.clear()
        self.note.set(text)

        def guarded():
            try:
                return True, work()
            except Exception as exc:
                return False, str(exc)

        def complete(out):
            self.running = False
            if out[0]:
                done(out[1])
            else:
                if self.report:
                    self.refresh_holds()
                self.note.set(out[1])
                messagebox.showwarning("磁盘助手", out[1], parent=self.window)

        self.service.submit(guarded, complete)

    def choose(self):
        if self.running:
            return
        value = filedialog.askdirectory(parent=self.window, title="选择授权范围，支持整盘或单个目录")
        if value:
            self.start(Path(value))

    def start(self, root):
        if self.running or self.service.busy:
            self.note.set("请等待上一项任务完成。")
            return
        duplicates, memory = self.duplicates.get(), self.memory.get()
        self.visited = 0

        def work():
            report = scan(root, duplicates=duplicates, cancel=self.cancel.is_set,
                          progress=lambda n: setattr(self, "visited", n), exclude=self.store.path.parent)
            if memory:
                protect_memory(report, self.service.memory_path)
            db = self.store.path.with_name("software.sqlite3")
            if report.clues and db.is_file():
                attach_software(report, SoftwareLog(db))
            self.store.record(report)
            return report

        def progress():
            if self.running and self.window.winfo_exists():
                self.note.set(f"本机扫描中 · 已遍历 {self.visited:,} 项")
                self.window.after(400, progress)

        self.run("扫描中", work, self.render)
        progress()

    def refresh_holds(self):
        self.receipts = self.store.held(self.report)
        self.holds.delete(*self.holds.get_children())
        for i, row in enumerate(self.receipts):
            self.holds.insert("", "end", iid=str(i), values=(
                stamp(row.at), size(row.item.length), row.item.relative, row.backup or row.item.keeper or "无"))

    def update_capacity(self, total, free):
        self.capacity.set(f"整盘已用 {size(total-free)} / {size(total)}   ·   可用 {size(free)}   ·   "
                          f"上次扫描范围 {size(self.report.logical)}")
        self.bar.configure(value=100*(total-free)/max(1, total))

    def render(self, report):
        self.report = report
        self.update_capacity(report.total, report.free)
        self.summary.configure(state="normal")
        self.summary.delete("1.0", "end")
        self.summary.insert("end", overview(report))
        self.summary.configure(state="disabled")
        for t in (self.large, self.pick):
            t.delete(*t.get_children())
        for i, item in enumerate(report.largest):
            self.large.insert("", "end", iid=str(i), values=(size(item.length), CATEGORIES[item.kind], item.relative))
        for i, item in enumerate(report.candidates):
            self.pick.insert("", "end", iid=str(i), values=(size(item.length),
                size(item.storage) if item.storage is not None else "未知", item.relative, item.reason))
        self.refresh_holds()
        self.tabs.select(self.summary)
        self.note.set(f"有 {len(report.candidates)} 项待核对，{len(self.receipts)} 项已暂存。可用 Ctrl 或 Shift 多选。")

    def selected(self, table, source):
        if not self.report or self.running or self.service.busy:
            return []
        values = [source[int(i)] for i in table.selection()]
        if not values:
            self.note.set("请先在表格中选择要处理的文件。")
        return values

    def select_temp(self):
        if self.report and not self.running:
            self.pick.selection_set([str(i) for i, item in enumerate(self.report.candidates) if item.kind == "temp"])

    def details(self, event):
        key = self.large.identify_row(event.y)
        if not key or not self.report:
            return
        item = self.report.largest[int(key)]
        hint = {"game": "建议先用游戏启动器核对安装、DLC 和存档，再使用平台的迁移功能。",
                "system": "属于系统或软件区域。可在 Windows 存储设置查看，避免手动移除。",
                "archive": "可能是下载包或个人备份。核对来源后再决定保留或迁出。",
                "protected": "个人资料、项目、记忆关联或其他受保护数据，不提供清理操作。",
                "media": "可选择其他盘迁出视频。字幕等配套文件需另行处理。",
                "app": "可能含缓存、配置和账号数据，请在应用内部核实。"}
        message = (f"{self.report.root / item.relative}\n大小 {size(item.length)}\n"
                   f"修改时间 {stamp(item.identity[3]/1e9)}\n分类 {CATEGORIES[item.kind]}\n\n"
                   + hint.get(item.kind, item.reason))
        self.service.show_text("文件来源线索 · 按路径和类型推测", message, parent=self.window)

    def locate(self):
        items = self.selected(self.large, self.report.largest if self.report else [])
        if items:
            try:
                path, _ = checked(self.report.root, items[0])
                windows_action("reveal_file", path)
            except (OSError, ValueError) as exc:
                self.note.set(str(exc))

    def transfer(self):
        items = self.selected(self.large, self.report.largest if self.report else [])
        if len(items) != 1 or items[0].kind not in {"media", "archive"}:
            self.note.set("请选择一个非保护区的视频或压缩包。")
            return
        dest = filedialog.askdirectory(parent=self.window, title="选择另一卷的目标文件夹")
        if dest:
            self.stage(items, Path(dest))

    def stage(self, items=None, destination=None):
        items = items or self.selected(self.pick, self.report.candidates if self.report else [])
        if not items:
            return
        known = sum(i.storage for i in items if i.storage is not None)
        unknown = sum(i.storage is None for i in items)
        title = "迁出并暂存原件" if destination else "暂存所选"
        detail = (f"复制到 {destination}，核验成功后暂存原件。恢复原件不会移除目标副本。"
                  if destination else f"文件磁盘大小估算合计 {size(known)}，另有 {unknown} 项未计入。")
        body = f"{detail}\n同盘暂存不会释放空间。请先退出相关程序。\n\n" + "\n\n".join(
            f"{i.relative}    {size(i.length)}\n{i.reason}" for i in items)

        def work():
            for n, item in enumerate(items):
                try:
                    self.store.stage(self.report, item, destination=destination)
                except Exception as exc:
                    raise ValueError(f"已完成 {n} 项后停止，未处理后续文件。{exc}") from exc
            return len(items)

        def done(count):
            moved = {i.relative for i in items}
            self.report.candidates = [i for i in self.report.candidates if i.relative not in moved and i.keeper not in moved]
            self.report.largest = [i for i in self.report.largest if i.relative not in moved]
            self.render(self.report)
            self.tabs.select(self.holds.master)
            self.note.set(f"已暂存 {count} 项，可恢复。尚未释放空间。处理完成后请重新扫描。")

        self.confirm(title, body, False, lambda: self.run("正在核验并暂存", work, done))

    def finish(self, purge):
        rows = self.selected(self.holds, self.receipts)
        if not rows:
            return
        title = "永久清除" if purge else "恢复"
        body = ("永久清除会跳过回收站，之后无法通过本助手恢复。请逐项核对。"
                if purge else "恢复到原路径。遇到同名占用或变化将停止，不覆盖。")
        body += "\n\n" + "\n".join(f"{r.item.relative}    {size(r.item.length)}" for r in rows)

        def done(pair):
            self.refresh_holds()
            usage = shutil.disk_usage(self.report.root)
            self.update_capacity(usage.total, usage.free)
            self.note.set(f"{title} {pair[0]} 项。整盘可用空间实测变化 {size(pair[1])}，可能包含其他程序写入。请重新扫描。")
        self.confirm(title, body, purge,
                     lambda: self.run("正在核验暂存记录", lambda: self.store.finish(self.report, rows, purge=purge), done))

    def confirm(self, title, body, permanent, execute):
        preview = self.service.show_text(title + "预览", f"扫描目录  {self.report.root}\n\n" + body,
                                         parent=self.window)
        preview.grab_set()

        def submit():
            if permanent and simpledialog.askstring("最终确认", "不可撤销。输入「永久清除」继续。", parent=preview) != "永久清除":
                return
            preview.destroy()
            execute()
        ttk.Button(preview, text="取消", command=preview.destroy).pack(side="left", padx=12, pady=8)
        ttk.Button(preview, text="确认" + title, command=submit).pack(side="right", padx=12, pady=8)

    def advice(self):
        if not self.report or self.running or self.service.busy:
            self.note.set("请先完成一次扫描。")
            return
        try:
            endpoint = chat_endpoint()
        except ValueError as exc:
            self.note.set(str(exc))
            return
        question = self.question.get().strip()[:1000]
        if not messagebox.askyesno("磁盘分析授权", f"向 {endpoint.base} 发送输入的问题、分类大小、增长数值、"
                            "编号、文件大小与天数。不会附加原始路径、文件名、记忆或正文。只给建议，不执行。",
                            parent=self.window):
            return

        def done(pair):
            answer, ids = pair
            self.pick.selection_set([str(i) for i in ids])
            if ids:
                self.tabs.select(self.pick.master)
                self.pick.see(str(ids[0]))
            self.note.set(f"已标出 {len(ids)} 条建议，文件未改动。")
            self.service.show_text("空间分析 · 仅供参考", answer, parent=self.window)
        self.run("分析中", lambda: advise(self.report, question,
                 lambda data: structured(endpoint, PROMPT, data), self.service.reviews.reviewer(endpoint)), done)
