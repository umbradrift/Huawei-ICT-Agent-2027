"""Desktop-only authorities for on-demand workflows."""

import json
import os
import sqlite3
import tkinter as tk
from datetime import datetime
from http.client import HTTPException
from pathlib import Path
from queue import SimpleQueue
from threading import Event, Thread
from tkinter import filedialog, messagebox, simpledialog, ttk
from tkinter.scrolledtext import ScrolledText
from uuid import uuid4

from ..assistant.catalog import Context
from ..desktop_forms import Form
from ..windows_diagnostics import probe
from .downloads import Downloads, category
from .recovery import Shelter, find_missing, leftovers, recover


def requested(text):
    """Keep game conversation and specific legacy slash commands out of the shortcuts."""
    import re

    text = text.strip()
    if text.startswith("/") or re.search("游戏|攻略|模组|MOD", text, re.IGNORECASE):
        return None
    for key, pattern in [
        ("checkup", r"电脑体检|整机体检|给电脑做.{0,4}体检|体检一下电脑"),
        ("queue", r"下载队列|断点续传|下载管理器|批量下载"),
        ("recover", r"找回.{0,8}(文件|文档|报告)|误删.{0,6}(文件|文档)|从回收站|找自动保存"),
        ("residue", r"卸载残留|卸载后.{0,6}(缓存|残留)"),
        ("repair", r"修复软件|重置.{0,5}(应用|软件)配置|恢复暂存配置"),
        ("screens", r"多显示器|双屏布局|主副屏|移到副屏|副屏刷新率"),
        ("peripherals", r"检查外设|外设管理|打印机脱机|检查打印队列|蓝牙配对"),
        ("audio", r"混音器|应用音量|测试麦克风|麦克风测试|测试扬声器"),
        ("install", r"安装前检查|运行库检查|检查运行库"),
        ("operate", r"软件使用引导|查软件教程|教我用.{1,12}软件"),
    ]:
        if re.search(pattern, text):
            return key
    return None


class Panel:
    def __init__(self, parent, service, title):
        self.service = service
        self.data = service.library.path.parent
        self.busy = False
        self.stop = Event()
        w = self.w = tk.Toplevel(parent)
        w.geometry("940x600")
        w.title(title)
        w.protocol("WM_DELETE_WINDOW", self.close)
        w.bind("<Destroy>", lambda event: self.stop.set() if event.widget == w else None)
        self.status = tk.StringVar(w, "只在点击后处理所选内容。")
        ttk.Label(w, textvariable=self.status, padding=8, wraplength=840).pack(fill="x", side="bottom")
        self.text = ScrolledText(w, wrap="word", height=12, padx=10, pady=10, state="disabled")
        self.text.pack(fill="both", expand=True, side="bottom", padx=10, pady=5)
        self.rows = []
        self.list = tk.Listbox(w, height=10, exportselection=False)
        self.list.pack(fill="both", expand=True, side="bottom", padx=10)
        self.list.bind("<<ListboxSelect>>", lambda _: self.call(self.inspect))
        self.bar()

    def close(self):
        if self.busy:
            self.stop.set()
            self.status.set("正在处理，等待当前操作结束后再关闭。")
        else:
            self.w.destroy()

    def bar(self):
        self.line = ttk.Frame(self.w, padding=5)
        self.line.pack(fill="x")

    def button(self, label, fn):
        ttk.Button(self.line, text=label, command=lambda: self.call(fn)).pack(side="left", padx=3)

    def call(self, fn):
        if self.busy:
            return
        try:
            fn()
        except Exception as exc:  # noqa: BLE001 - present optional driver errors at the UI boundary
            messagebox.showwarning("操作未完成", str(exc), parent=self.w)

    def run(self, work, done):
        if self.busy:
            return
        self.busy = True
        self.stop.clear()
        self.status.set("正在处理…")
        result = SimpleQueue()

        def execute():
            try:
                result.put((True, work()))
            except Exception as exc:  # noqa: BLE001 - always deliver one outcome to the Tk thread
                result.put((False, exc))

        def poll():
            if result.empty():
                self.w.after(120, poll)
                return
            success, value = result.get()
            self.busy = False
            self.status.set("处理结束，请核对结果。" if success else "未完成，请查看详情。")
            if success:
                self.call(lambda: done(value))
            else:
                self.show(str(value))
            self.finished()

        Thread(target=execute, daemon=True).start()
        self.w.after(120, poll)

    def finished(self):
        pass

    def show(self, text):
        self.text.configure(state="normal")
        self.text.delete("1.0", "end")
        self.text.insert("1.0", text)
        self.text.configure(state="disabled")

    def display(self, rows, label):
        self.rows = list(rows)
        self.list.delete(0, "end")
        for row in self.rows:
            self.list.insert("end", label(row))
        if self.rows:
            self.list.selection_set(0)

    def selected(self):
        selected = self.list.curselection()
        if not selected:
            raise ValueError("请先选择一个项目。")
        return self.rows[selected[0]]

    def inspect(self):
        if self.list.curselection():
            self.show(str(self.selected()))

    def agree(self, msg):
        return messagebox.askyesno("只确认本次操作", msg, parent=self.w, default="no")


class Maintenance(Panel):
    def __init__(self, parent, service, mode, goal=""):
        super().__init__(parent, service, "软件异常修复与残留暂存")
        self.store = Shelter(self.data / "held.sqlite3")
        self.button("按症状排查", lambda: self.diagnose(goal))
        self.button("选配置试重置", self.config)
        self.button("查卸载残留", self.scan)
        self.button("从卸载记录选", self.removed)
        self.bar()
        self.button("预览所选暂存", self.preview)
        self.button("查看暂存历史", self.history)
        self.button("核对并恢复", self.restore)
        self.button("回收所选缓存", self.recycle)
        self.show(
            "软件闪退或设置损坏时，先排查，再关闭软件。仅在怀疑用户配置损坏时试重置。"
            "确认后将原配置改名留在原目录。重新打开软件让它生成默认配置，回到诊断窗口按原范围复查。\n\n"
            "卸载后可按普通软件的 AppData 目录名查找缓存、日志和配置。"
            "同名不能证明归属。暂存不删除文件，也不会释放磁盘空间。"
        )
        self.history_mode = False
        if mode == "residue" and goal:
            self.w.after_idle(lambda: self.call(lambda: self.scan(goal)))

    def recycle(self):
        if not self.history_mode:
            raise ValueError("请从暂存历史中选择卸载缓存。")
        key = self.selected()[0]
        plan, _ = self.store.get(key)
        if self.agree(
            f"仅在确认不用后继续。将下列暂存缓存交给系统回收，助手将无法恢复，"
            f"回收站可用性由系统决定。\n{plan.saved}\n{plan.stamp['size']:,} 字节"
        ):
            self.run(lambda: self.store.recycle_cache(key, confirmed=True), lambda _: self.history())

    def diagnose(self, goal):
        from ..diagnostic_panel import DiagnosticPanel

        DiagnosticPanel(self.w, self.service, goal)

    def config(self):
        path = filedialog.askopenfilename(parent=self.w, title="选择个人 AppData 内的应用配置")
        if path:
            self.prepare(Path(path), "试重置软件配置")

    def removed(self):
        from ..assistant.panel import select_one
        from ..software_inventory import SoftwareLog

        database = self.data / "software.sqlite3"
        if not database.is_file():
            raise ValueError("请先在软件管理中扫描软件清单。")
        names = []
        seen = set()
        for _, action, name, _ in SoftwareLog.read_history(database):
            if action not in ("新出现", "不再列出") or name in seen:
                continue
            seen.add(name)
            if action == "不再列出":
                names.append(name)
        index = select_one(self.w, "近期不再列出的软件 · 可能已改名或重新安装", names)
        if index is not None:
            self.scan(names[index])

    def scan(self, initial=""):
        name = simpledialog.askstring(
            "检查残留",
            "输入 AppData 下的准确软件目录名，仅读取本机。",
            initialvalue=initial[:80],
            parent=self.w,
        )
        if name:

            def done(items):
                self.history_mode = False
                self.display(items, str)
                self.show(f"发现 {len(items)} 个候选。请先核实应用确已卸载，配置可能包含个人资料。")

            self.run(lambda: leftovers(name, self.store.roots), done)

    def preview(self):
        if self.history_mode:
            raise ValueError("请先查找残留。")
        self.prepare(self.selected(), "暂存卸载残留")

    def prepare(self, path, reason):
        def done(plan):
            self.show(plan.describe())
            if self.agree(plan.describe()):
                self.run(lambda: self.store.apply(plan, confirmed=True), lambda _: self.history())

        self.run(lambda: self.store.preview(path, reason), done)

    def history(self):
        self.history_mode = True
        self.display(self.store.history(), lambda r: f"{r[4]} UTC · {r[3]} · {r[2]} · {r[1]}")
        self.show("选中暂存记录后可恢复。移动中断会先核对两处位置。恢复不会覆盖同名内容。")

    def restore(self):
        if not self.history_mode:
            raise ValueError("请先选择暂存历史。")
        key = self.selected()[0]

        def done(result):
            plan, state = result
            if state != "held":
                self.history()
                return
            if self.agree("将暂存内容移回原位置，先关闭程序。\n" + plan.describe()):
                self.run(lambda: self.store.restore(key, confirmed=True), lambda _: self.history())

        self.run(lambda: self.store.reconcile(key), done)


class Finder(Panel):
    def __init__(self, parent, service):
        super().__init__(parent, service, "文件找回 · 恢复到新目录")
        self.query = ttk.Entry(self.line, width=24)
        self.query.pack(side="left", padx=6)
        for label, mode in [
            ("选文件夹", "folder"),
            ("查自动保存", "office"),
            ("查回收站", "bin"),
            ("近期记录", "recent"),
        ]:
            self.button(label, lambda k=mode: self.search(k))
        self.button("恢复副本", lambda: self.save(False))
        self.button("从助手备份还原", lambda: self.save(True))
        self.show(
            "输入文件名片段，选择查找范围。自动保存会检查本机 Office 常用恢复目录。"
            "回收站仅读取当前用户可见的文件条目。助手备份请按 backup.zip 或 save.zip 搜索。"
            "仅复制支持的数据文件，不能恢复已经彻底删除的内容。"
        )

    def search(self, mode):
        q = self.query.get().strip()
        if not q:
            raise ValueError("请输入文件名片段。")
        folders = []
        if mode == "folder":
            path = filedialog.askdirectory(parent=self.w, mustexist=True)
            if not path:
                return
            folders.append(path)
        if mode == "office":
            for k, suffix in [
                ("APPDATA", "Microsoft/Word"),
                ("APPDATA", "Microsoft/Excel"),
                ("LOCALAPPDATA", "Microsoft/Office/UnsavedFiles"),
            ]:
                if os.environ.get(k) and (p := Path(os.environ[k]) / suffix).is_dir():
                    folders.append(p)

        def done(result):
            items, partial = result
            self.display(items, lambda item: f"{item.origin} · {item.name} · {item.identity[2]:,} 字节")
            self.show(
                f"显示 {len(items)} 项，按修改时间排序。"
                + ("范围未查完。" if partial else "")
                + ({"bin": " 回收站最多读取前 2000 项。", "recent": " 最多读取前 500 条记录。"}.get(mode, ""))
            )

        self.run(
            lambda: find_missing(
                q,
                folders,
                probe("recycle") if mode == "bin" else [],
                probe("recent") if mode == "recent" else [],
            ),
            done,
        )

    def inspect(self):
        item = self.selected()
        stamp = datetime.fromtimestamp(item.identity[3] / 1e9)
        self.show(f"{item.name}\n{item.path}\n最后修改 {stamp:%Y-%m-%d %H:%M:%S}")

    def save(self, archive):
        item = self.selected()
        dest = filedialog.askdirectory(parent=self.w, mustexist=True, title="选择新副本父目录")
        if dest and self.agree(
            f"将{'备份内文件' if archive else item.name}复制到新目录？\n{item.path}\n→ {dest}"
        ):
            ctx = Context(self.data, destination=dest, token=uuid4().hex, cancel=self.stop.is_set)
            self.run(
                lambda: recover(ctx, item, archive=archive), lambda r: self.show(r.fact + "\n" + r.local)
            )


class QueuePanel(Panel):
    def __init__(self, parent, service):
        super().__init__(parent, service, "下载队列 · 公开直链")
        self.queue = Downloads(self.data / "downloads.sqlite3")
        self.button("添加", self.add)
        self.button("启动或继续所选", lambda: self.start(False))
        self.button("依次下载待办", lambda: self.start(True))
        ttk.Button(self.line, text="暂停", command=self.stop.set).pack(side="left")
        self.button("移除记录", self.remove)
        self.button("核对中断", self.recover)
        self.button("刷新", self.refresh)
        self.refresh()
        self.show(
            "添加无登录信息、无查询参数的公开 HTTPS 文件直链。队列在本机保存地址、目录和未完成的分段。"
            "有强 ETag 且服务器允许时续传，否则从头开始。按扩展名分类，结果统一保留 .download 后缀。"
        )

    def refresh(self):
        labels = {
            "queued": "等待",
            "running": "下载中或中断",
            "failed": "失败",
            "paused": "暂停",
            "done": "完成",
            "duplicate": "已复用",
        }
        self.display(
            self.queue.rows(),
            lambda r: (
                f"{labels[r['status']]} · {category(r['url'])} · "
                f"{r['received']:,} / {r['total'] or '?'} 字节 · {r['url']}"
            ),
        )

    finished = refresh

    def inspect(self):
        r = self.selected()
        where = json.loads(r["receipt"])["root"] if r["receipt"] else r["folder"]
        self.show(
            f"{r['url']}\n{where}\nSHA-256  {r['digest'] or '等待完成'}\n"
            f"发行方参考值  {r['expected'] or '未提供，不能证明来源可信'}"
        )

    def add(self):
        data = Form(
            self.w,
            "地址会保存在本机，勿填密钥和登录链接",
            [("url", "公开 HTTPS 直链", "", 2), ("digest", "SHA-256（可选）", "", 1)],
        ).result
        if data and (folder := filedialog.askdirectory(parent=self.w, mustexist=True)):
            self.queue.add(data["url"], folder, data["digest"])
            self.refresh()

    def start(self, batch):
        from ..assistant.panel import confirm

        items = [r for r in self.queue.rows() if r["status"] == "queued"] if batch else [self.selected()]
        if not items or not confirm(
            self.w,
            "确认本次联网下载",
            "\n\n".join(f"{r['url']}\n保存至 {r['folder']}\n校验值 {r['expected'] or '无'}" for r in items),
        ):
            return

        def work():
            errors = []
            for r in items:
                if self.stop.is_set():
                    break
                try:
                    self.queue.run(r["id"], self.stop.is_set)
                except (OSError, ValueError, HTTPException, sqlite3.Error) as exc:
                    errors.append(f"{r['url']}  {exc}")
            return "\n".join(errors) or "队列处理已停止或结束，请核对各项状态。"

        self.run(work, self.show)
        self.progress()

    def progress(self):
        if self.busy:
            self.refresh()
            self.w.after(700, self.progress)

    def remove(self):
        key = self.selected()["id"]
        if self.agree("移除本机队列记录和未完成分段？已下载的文件保留。"):
            self.queue.remove(key)
            self.refresh()

    def recover(self):
        if self.agree("确认其他窗口和进程已停止此下载？核对后改为暂停，不自动联网。"):
            self.queue.recover(self.selected()["id"])
            self.refresh()


class DevicePanel(Panel):
    def __init__(self, parent, service, mode):
        super().__init__(
            parent,
            service,
            {
                "peripherals": "外设与打印队列",
                "screens": "多显示器与窗口布局",
                "audio": "音量混合与输入输出测试",
            }[mode],
        )
        from ..windows_settings import open_page

        self.mode = mode
        self.previous = None
        self.moves = []
        self.volumes = []
        self.button("检查或复查", self.refresh)
        if mode == "screens":
            pages = [("显示设置", "display"), ("刷新率设置", "advanced_screen")]
            self.button("放置窗口", self.arrange)
            self.button("恢复上次位置", self.restore)
            self.show(
                "点击检查，再选择目标屏和要移动的普通窗口。分辨率、主屏、刷新率、缩放和排列在系统设置中确认。"
                "改动后点复查，若有差异将显示前后变化。缩放参考值受进程 DPI 感知模式影响。"
            )
        elif mode == "peripherals":
            pages = [
                ("蓝牙配对", "bluetooth"),
                ("打印机", "printer"),
                ("相机", "camera"),
                ("声音", "sound"),
                ("麦克风权限", "mic"),
            ]
            self.show(
                "检查音频、摄像头、蓝牙、输入设备、USB 设备和打印机。异常码仅作线索。"
                "在系统页面检查连接、配对或授权后点击复查。"
            )
        else:
            pages = [("输入与输出", "sound"), ("混音器", "mixer"), ("麦克风权限", "mic")]
            self.button("调整所选音量", self.adjust)
            self.button("恢复上次音量", self.undo_volume)
            self.button("测麦克风", self.mic)
            self.button("测输出", self.tone)
            self.bar()
            self.show(
                "检查默认播放设备的应用音量，仅在修改前确认的同一会话上操作。"
                "设备选择和路由在系统声音设置里完成。麦克风只在单独授权后采样两秒。"
            )
        for label, page in pages:
            self.button(label, lambda key=page: open_page(key))

    def refresh(self):
        from . import devices

        if self.mode == "peripherals":
            self.run(lambda: devices.peripheral_report(probe), lambda rows: self.compare(rows, str))
        elif self.mode == "screens":
            self.compare(devices.screens(), lambda screen: screen.describe())
        else:
            sessions = devices.sessions()
            self.compare(
                [(key, entry[:3]) for key, entry in sessions.items()],
                lambda row: (
                    f"{row[1][0]} · PID {row[0][1]} · {row[1][1]}%" + (" · 静音" if row[1][2] else "")
                ),
            )

    def inspect(self):
        if self.list.curselection():
            self.status.set(self.list.get(self.list.curselection()[0]))

    def compare(self, rows, label):
        self.display(rows, label)
        current = {label(row) for row in rows}
        message = f"本次取得 {len(rows)} 项。"
        if self.previous is not None:
            diff = ["此前  " + r for r in sorted(self.previous - current)]
            diff.extend("当前  " + r for r in sorted(current - self.previous))
            message += "\n" + ("\n".join(diff) or "与上次读取相同。")
        self.previous = current
        self.show(message)

    def arrange(self):
        from ..assistant.panel import select_one
        from . import devices

        screen = self.selected()
        choices = devices.windows()
        n = select_one(self.w, "选择普通窗口", [f"{w.executable} · {title}" for w, title in choices])
        if n is None:
            return
        layouts = ["铺满工作区", "左半屏", "右半屏"]
        k = select_one(self.w, "窗口位置", layouts)
        if k is None or not self.agree(f"{choices[n][1]}\n移动到 {screen.describe()} · {layouts[k]}？"):
            return
        if screen not in devices.screens():
            raise ValueError("显示器已变化，请刷新。")
        target = devices.placement(screen, layouts[k])
        before, after = devices.place(choices[n], target)
        self.moves.append((choices[n], before, after, devices.screens()))
        self.show(
            f"原位置 {before}\n实际位置 {after}\n" + ("已核对。" if target == after else "未达到预期布局。")
        )

    def restore(self):
        from . import devices

        if not self.moves:
            raise ValueError("本窗口没有待恢复的布局。")
        selection, before, after, screens = self.moves[-1]
        if self.agree(f"恢复 {selection[1]} 到 {before}？"):
            if devices.screens() != screens:
                raise ValueError("显示器布局已改变，请手动调整。")
            _, actual = devices.place(selection, before, expected=after)
            self.moves.pop()
            self.show(f"实际位置 {actual}。" + ("已恢复。" if before == actual else "未完全恢复。"))

    def adjust(self):
        from .devices import adjust

        key, current = self.selected()
        target = simpledialog.askinteger(
            "调节音量",
            f"{current[0]} 当前 {current[1]}%，输入新音量（不改变静音）",
            minvalue=0,
            maxvalue=100,
            parent=self.w,
        )
        if target is not None and self.agree(f"将 {current[0]} 的会话音量从 {current[1]}% 改为 {target}%？"):
            actual = adjust(key, current, target)
            self.volumes.append((key, current, actual))
            self.refresh()

    def undo_volume(self):
        from .devices import adjust

        if not self.volumes:
            raise ValueError("本窗口没有待恢复的音量。")
        key, before, after = self.volumes[-1]
        if self.agree(f"恢复 {before[0]} 音量到 {before[1]}%？"):
            adjust(key, after, before[1])
            self.volumes.pop()
            self.refresh()

    def mic(self):
        from .devices import microphone

        if self.agree("对系统默认输入采样两秒，计算峰值。请说几句话。音频不保存、不上传。"):
            self.run(microphone, self.show)

    def tone(self):
        from .devices import test_tone

        if self.agree("请先调低音量。用默认输出播放系统提示音？"):
            self.show(test_tone())


class CheckupPanel(Panel):
    def __init__(self, parent, service):
        super().__init__(parent, service, "电脑体检")
        self.list.pack_forget()
        self.button("开始体检或复查", self.start)
        self.show(
            "本机检查硬件、磁盘空间、软件、启动项、网络配置、设备、负载和异常日志。"
            "只保留最近 20 份数字指标用于比较。不会联网测试或更改设置。"
        )

    def start(self):
        from .checkup import checkup

        ctx = Context(self.data, reader=probe, cancel=self.stop.is_set)
        self.run(lambda: checkup(ctx), lambda result: self.show(result.fact + "\n\n" + result.local))
