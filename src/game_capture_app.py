"""Windows desktop entry point for user-triggered game screenshots."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import ctypes as ct
from ctypes import wintypes as wt
from io import BytesIO
import os
from pathlib import Path
from queue import Empty, SimpleQueue
import sys
from threading import Event, Thread
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

from .game_capture import CaptureLibrary, CaptureSession, MAX_IMAGE_BYTES
from .browser_panel import open_browser_task
from .everyday.panels import Maintenance, DevicePanel, Finder, QueuePanel, CheckupPanel, requested as daily_request
from .system_tools import TOOLS as SYSTEM_TOOLS, requested as system_request
from . import desk
from .companion import AGENT, GAMES, requested as companion_request
from .study import TOOLS as STUDY_TOOLS, requested as study_request
from .assistant.panel import TaskCenter, requested as task_request
from .assistant.knowledge import Knowledge
from .operator_panel import OperatorPanel
from .desktop_operator import requested as operator_request
from .cleanup_panel import CleanupPanel
from .computer_agent import requested as computer_request
from .computer_panel import ComputerPanel
from .diagnostic_panel import DiagnosticPanel
from .diagnostics import route as diagnostic_request
from .disk_panel import DiskPanel
from .software_panel import SoftwarePanel
from .software_advisor import software_request
from .settings_panel import SettingsPanel
from .settings_workflow import route as settings_request
from .disk_space import disk_request
from .dps_panel import open_dps
from .file_task_panel import open_file_task
from .game_chat_panel import GameChatPanel
from .game_conversation import GameCatalog
from .game_manuals import GameManuals
from .memory_workflow import ScreenshotEvidence
from .mod_panel import ModPanel, mod_request
from .mod_quick_panel import QuickPanel
from .performance_panel import PerformancePanel
from .research_panel import ResearchPanel
from .screenshot_panel import ScreenshotPanel, export_capture
from .windows_game_capture import Windows, grab


def _hotkeys(windows, events, stopping, capture_key):
    user = windows.user
    user.RegisterHotKey.argtypes = [wt.HWND, ct.c_int, wt.UINT, wt.UINT]
    user.UnregisterHotKey.argtypes = [wt.HWND, ct.c_int]
    user.PeekMessageW.argtypes = [ct.POINTER(wt.MSG), wt.HWND, wt.UINT, wt.UINT, wt.UINT]
    registered = []
    for identifier, key in [(1, 0x7A), (2, 0x6F + capture_key), (3, 0x20)]:
        if user.RegisterHotKey(None, identifier, 0x4003, key):  # Ctrl+Alt, no repeat
            registered.append(identifier)
        else:
            events.put(("conflict", key - 0x6F if identifier!=3 else None))
    try:
        message = wt.MSG()
        while not stopping.is_set():
            while user.PeekMessageW(ct.byref(message), None, 0x0312, 0x0312, 1):
                if message.wParam==3:
                    events.put(("launcher",None))
                elif message.wParam in (1,2):
                    events.put(("bind" if message.wParam == 1 else "capture", windows.foreground()))
            stopping.wait(0.03)
    finally:
        for identifier in registered:
            user.UnregisterHotKey(None, identifier)


class CaptureApp:
    def __init__(self, root, library, capture_key):
        self.root = root
        self.library = library
        self.windows = Windows()
        self.session = CaptureSession(library, self.windows.inspect, grab)
        self.key = f"Ctrl+Alt+F{capture_key}"
        self.events = SimpleQueue()
        self.stopping = Event()
        self.worker = ThreadPoolExecutor(max_workers=1)
        self.window = None
        self.identity = None
        self.bound_identity = None
        self.capture_group = None
        self.game_id = None
        self.approved = None
        self.busy = False
        self.overlay_visible = False

        root.title("电脑助手 · 工作台")
        self.initial_planner = os.getenv("ICT_PLANNER","direct")
        root.geometry("1080x750")
        root.minsize(820,570)
        root.protocol("WM_DELETE_WINDOW", self.close)
        self.tabs = ttk.Notebook(root)
        self.tabs.pack(fill="both",expand=True)
        home = ttk.Frame(self.tabs)
        body = self.gallery_page = ttk.Frame(self.tabs,padding=14)
        self.tabs.add(home,text="  智能工作台  ")
        self.tabs.add(body,text="  游戏与截图  ")
        ttk.Label(body, text=f"回到游戏，按 Ctrl+Alt+F11 绑定，按 {self.key} 截图。").pack(anchor="w")
        self.target = tk.StringVar(value="尚未绑定游戏")
        ttk.Label(body, textvariable=self.target).pack(anchor="w", pady=(6, 0))
        self.status = tk.StringVar()
        self.screenshot_panel = ScreenshotPanel(root, library, self.status)
        bundled = Path(__file__).resolve().parents[1] / "docs" / "game-knowledge"
        self.catalog = GameCatalog(bundled)
        manuals = GameManuals(bundled, library.path.parent / "game-manuals")
        self.research = ResearchPanel(root, self.catalog, manuals, self.screenshot_panel)
        self.cleanup = CleanupPanel(root, self.screenshot_panel)
        self.performance = PerformancePanel(root, self.screenshot_panel, self.windows.inspect)
        self.chat = GameChatPanel(root, self.catalog, manuals, self.screenshot_panel, self.select_game,
                                  self.tools_menu, self.research.ask_missing, self.suggest_game,
                                  self.local_request)
        ttk.Label(body, textvariable=self.status, wraplength=495).pack(anchor="w", pady=(2, 8))

        toolbar = ttk.Frame(body)
        toolbar.pack(fill="x")
        ttk.Button(toolbar, text="任务中心", command=lambda: TaskCenter(root, self)).pack(side="left", padx=(0, 8))
        ttk.Label(toolbar, text="图库").pack(side="left")
        self.game = ttk.Combobox(toolbar, state="readonly", width=20)
        self.game.pack(side="left", padx=6)
        self.game.bind("<<ComboboxSelected>>", lambda _: self.refresh())
        ttk.Button(toolbar, text="导入截图", command=self.import_image).pack(side="right")
        self.rows = ttk.Treeview(body, columns=("time", "source", "size"), show="headings", height=5)
        for key, title, width in [("time", "时间", 195), ("source", "来源", 105), ("size", "分辨率", 105)]:
            self.rows.heading(key, text=title)
            self.rows.column(key, width=width)
        self.rows.pack(fill="x", pady=8)
        self.rows.bind("<<TreeviewSelect>>", self.preview)
        self.thumbnail = ttk.Label(body, anchor="center")
        self.thumbnail.pack(fill="both", expand=True)
        actions = ttk.Frame(body)
        actions.pack(anchor="e")
        ttk.Button(actions, text="导出原图", command=self.export_image).pack(side="left", padx=5)
        ttk.Button(actions, text="复制截图 ID", command=self.copy_id).pack(side="left")
        vision_actions = ttk.Frame(body)
        vision_actions.pack(anchor="e", pady=(8, 0))
        self.tools_menu(vision_actions).pack(side="right", padx=(5, 0))
        ttk.Button(vision_actions, text="游戏对话", command=self.open_chat).pack(side="left", padx=(0, 5))
        ttk.Button(vision_actions, text="问这张图", command=self.ask_about_image).pack(side="left")
        ttk.Button(vision_actions, text="记住截图",
                   command=lambda: self.ask_about_image(remember=True)).pack(side="left", padx=5)
        ttk.Button(vision_actions, text="回看记忆证据",
                   command=self.screenshot_panel.evidence).pack(side="left")

        from .desk.dashboard import Dashboard
        self.home = Dashboard(home,self)
        from .desk.proactive import start
        start(self,toolbar)
        self.overlay = tk.Toplevel(root)
        self.overlay.withdraw()
        self.overlay.overrideredirect(True)
        buttons = ttk.Frame(self.overlay, padding=4)
        buttons.pack()
        ttk.Button(buttons, text="聊天", command=self.open_chat).pack(side="left", padx=2)
        ttk.Button(buttons, text="截图", command=self.capture).pack(side="left", padx=2)
        ttk.Button(buttons, text="图库", command=self.show_gallery).pack(side="left", padx=2)
        self.overlay.update_idletasks()
        self.exclude_from_capture(self.root)
        self.refresh_games()
        Thread(target=_hotkeys, args=(self.windows, self.events, self.stopping, capture_key),
               daemon=True).start()
        root.after(40, self.poll_events)
        root.after(250, self.update_overlay)

    def open_specialist(self, owner, key, goal):
        if key == "performance":
            self.performance.open(self.capture_group or "未绑定", self.window)
        else:
            panel = {"health": DiagnosticPanel, "software": SoftwarePanel, "space": DiskPanel}[key]
            panel(owner, self.screenshot_panel, goal)

    def open_task_panel(self, owner, key, goal):
        service = self.screenshot_panel
        if key in desk.TOOLS:
            return desk.open_desk(owner,self,key,goal)
        if key in AGENT:
            from .companion.agent_panel import AgentPanel
            return AgentPanel(owner, self, key)
        if key in GAMES:
            from .companion.game_panel import GamePanel
            return GamePanel(owner, self, key)
        if key in SYSTEM_TOOLS:
            from .system_tools.panel import SystemPanel
            return SystemPanel(owner, service, key)
        if key in STUDY_TOOLS:
            from .study.panel import StudyPanel
            return StudyPanel(owner, service, key)
        handlers = {
            "repair": lambda: Maintenance(owner, service, key, goal),
            "residue": lambda: Maintenance(owner, service, key),
            "recover": lambda: Finder(owner, service),
            "queue": lambda: QueuePanel(owner, service),
            "peripherals": lambda: DevicePanel(owner, service, key),
            "screens": lambda: DevicePanel(owner, service, key),
            "audio": lambda: DevicePanel(owner, service, key),
            "checkup": lambda: CheckupPanel(owner, service),
            "file_manager": lambda: open_file_task(owner, service, goal),
            "disk_manager": lambda: DiskPanel(owner, service, goal),
            "install": lambda: SoftwarePanel(owner, service, goal),
            "settings": lambda: SettingsPanel(owner, service, goal),
            "diagnose": lambda: DiagnosticPanel(owner, service, goal),
            "operate": lambda: OperatorPanel(owner, service, goal),
            "browser": lambda: open_browser_task(owner, service, goal),
            "tune": lambda: self.performance.open(self.capture_group or "未绑定", self.window),
            "mods": lambda: QuickPanel(owner, service, goal, self.game_id),
            "prism": lambda: ModPanel(owner, service, goal),
            "dps": lambda: open_dps(owner, service, self.game_id),
            "game_chat": self.open_chat,
            "cleanup": self.cleanup.edit,
            "joint": lambda: ComputerPanel(owner, self, goal),
            "memories": lambda: Knowledge(owner, service),
        }
        if key not in handlers:
            raise ValueError("未知专项入口。")
        return handlers[key]()

    def local_request(self, text):
        match = task_request(text)
        if match:
            TaskCenter(self.chat.window, self, text.strip()[match.end():].strip())
            return True
        if computer_request(text):
            goal = text[3:].strip() if text.lower().startswith("/pc") else text
            ComputerPanel(self.chat.window, self, goal)
            return True
        key = desk.requested(text) or companion_request(text) or study_request(text) or system_request(text) or daily_request(text)
        if key:
            self.open_task_panel(self.chat.window, key, text)
            return True
        if operator_request(text):
            goal = text.strip()
            if goal.lower().startswith("/desktop"):
                goal = goal[8:].strip()
            OperatorPanel(self.chat.window, self.screenshot_panel, goal)
            return True
        if text.strip().lower().split(maxsplit=1)[:1] == ["/settings"]:
            SettingsPanel(self.chat.window, self.screenshot_panel, text)
            return True
        if diagnostic_request(text):
            DiagnosticPanel(self.chat.window, self.screenshot_panel, text)
            return True
        if disk_request(text):
            DiskPanel(self.chat.window, self.screenshot_panel, text)
            return True
        if text.lower().startswith(("/mod ", "/mods ")) or mod_request(text):
            request = text.split(" ", 1)[1] if text.lower().startswith(("/mod ", "/mods ")) else text
            if self.game_id == "minecraft":
                ModPanel(self.chat.window, self.screenshot_panel, request)
            else:
                QuickPanel(self.chat.window, self.screenshot_panel, request, self.game_id)
            return True
        if settings_request(text):
            SettingsPanel(self.chat.window, self.screenshot_panel, text)
            return True
        if software_request(text):
            SoftwarePanel(self.chat.window, self.screenshot_panel, text)
            return True
        return self.cleanup.local_request(text)

    def tools_menu(self, parent):
        button = ttk.Menubutton(parent, text="工具")
        menu = tk.Menu(button, tearoff=False)
        target_owner = lambda: self.chat.window if self.chat.window and self.chat.window.winfo_viewable() else self.root
        desk_menu = tk.Menu(menu,tearoff=False)
        for key,(name,_,_) in desk.TOOLS.items():
            desk_menu.add_command(label=name, command=lambda k=key:self.open_task_panel(target_owner(),k,""))
        menu.add_cascade(label="智能工作台",menu=desk_menu)
        daily = tk.Menu(menu, tearoff=False)
        for key, name in [
            ("operate", "软件使用引导"), ("repair", "故障修复与恢复"), ("install", "安装预检与软件管理"),
            ("residue", "卸载残留"), ("recover", "文件找回"), ("queue", "下载管理"),
            ("peripherals", "外设管理"), ("screens", "多显示器"), ("audio", "音频管理"), ("checkup", "电脑体检"),
        ]:
            daily.add_command(label=name, command=lambda k=key: self.open_task_panel(target_owner(), k, ""))
        menu.add_cascade(label="常用工具", menu=daily)
        study = tk.Menu(menu, tearoff=False)
        for key, (name, _) in STUDY_TOOLS.items():
            study.add_command(label=name, command=lambda k=key: self.open_task_panel(target_owner(), k, ""))
        menu.add_cascade(label="办公与学习", menu=study)
        system = tk.Menu(menu, tearoff=False)
        for key, (name, _) in SYSTEM_TOOLS.items():
            system.add_command(label=name, command=lambda k=key: self.open_task_panel(target_owner(), k, ""))
        menu.add_cascade(label="系统管理", menu=system)
        extra = tk.Menu(menu, tearoff=False)
        for key, (name, _) in GAMES.items():
            extra.add_command(label=name, command=lambda k=key: self.open_task_panel(target_owner(), k, ""))
        menu.add_cascade(label="游戏分析与档案", menu=extra)
        agent = tk.Menu(menu, tearoff=False)
        for key, (name, _) in AGENT.items():
            agent.add_command(label=name, command=lambda k=key: self.open_task_panel(target_owner(), k, ""))
        menu.add_cascade(label="智能体协作", menu=agent)
        actions = [
            ("通用助手 · 任务中心", lambda: TaskCenter(target_owner(), self)),
            ("记忆与经验", lambda: Knowledge(target_owner(), self.screenshot_panel)),
            ("电脑助手 · 联合排查", lambda: ComputerPanel(target_owner(), self)),
            ("网页操作", lambda: open_browser_task(target_owner(), self.screenshot_panel)),
            ("游戏性能调优", lambda: self.performance.open(self.capture_group or "未绑定", self.window)),
            ("登记冷门游戏", lambda: self.research.register(self.register_game)),
            ("研究缺失手册", lambda: self.research.ask_missing(self.identity, retry=True)),
            ("全队 DPS", lambda: open_dps(target_owner(), self.screenshot_panel, self.game_id)),
            ("MOD 助手 · 批量安装", lambda: QuickPanel(target_owner(), self.screenshot_panel, game=self.game_id)),
            ("MOD 助手 · Minecraft", lambda: ModPanel(target_owner(), self.screenshot_panel)),
            ("桌面操作助手", lambda: OperatorPanel(target_owner(), self.screenshot_panel)),
            ("Windows 系统设置", lambda: SettingsPanel(target_owner(), self.screenshot_panel)),
            ("电脑故障诊断", lambda: DiagnosticPanel(target_owner(), self.screenshot_panel)),
            ("软件安装与管理", lambda: SoftwarePanel(target_owner(), self.screenshot_panel)),
            ("磁盘空间助手", lambda: DiskPanel(target_owner(), self.screenshot_panel)),
            ("文件助手", lambda: open_file_task(target_owner(), self.screenshot_panel)),
            ("内存清理参数", self.cleanup.edit),
            ("内存参数恢复手册", self.cleanup.guide),
            ("一键内存整理", self.cleanup.user_launch),
        ]
        for label, action in actions:
            menu.add_command(label=label, command=action)
        button.configure(menu=menu)
        return button

    def register_game(self, game):
        self.chat.add_game(game)
        self.select_game(game)

    def suggest_game(self, name):
        if not messagebox.askyesno("确认游戏", f"将这轮提到的「{name}」设为当前游戏？",
                                   parent=self.chat.window):
            return
        existing = next((game for game in self.catalog.games.values() if game.name.casefold() == name.casefold()),
                        None) or self.catalog.identify(name)
        if existing:
            self.select_game(existing)
        else:
            self.research.register(self.register_game, name)

    def exclude_from_capture(self, window):
        user = self.windows.user
        user.GetAncestor.argtypes = [wt.HWND, wt.UINT]
        user.GetAncestor.restype = wt.HWND
        user.SetWindowDisplayAffinity.argtypes = [wt.HWND, wt.DWORD]
        hwnd = user.GetAncestor(window.winfo_id(), 2) or window.winfo_id()
        user.SetWindowDisplayAffinity(hwnd, 0x11)
        return hwnd

    def show_gallery(self):
        self.tabs.select(self.gallery_page)
        self.root.deiconify()
        self.root.lift()

    def hide_overlay(self):
        if self.overlay_visible:
            self.overlay.withdraw()
            self.overlay_visible = False

    def update_overlay(self):
        state = self.windows.inspect(self.window) if self.window else None
        if self.busy or not state or not state.foreground or not state.display:
            self.hide_overlay()
        else:
            user = self.windows.user
            user.GetWindowRect.argtypes = [wt.HWND, ct.POINTER(wt.RECT)]
            rect = wt.RECT()
            if user.GetWindowRect(self.window.hwnd, ct.byref(rect)):
                self.place_overlay(rect, state.display)
        self.root.after(250, self.update_overlay)

    def place_overlay(self, rect, display):
        user = self.windows.user
        get_style = user.GetWindowLongPtrW
        get_style.argtypes = [wt.HWND, ct.c_int]
        get_style.restype = ct.c_ssize_t
        set_style = user.SetWindowLongPtrW
        set_style.argtypes = [wt.HWND, ct.c_int, ct.c_ssize_t]
        set_style.restype = ct.c_ssize_t
        user.SetWindowPos.argtypes = [wt.HWND, wt.HWND, ct.c_int, ct.c_int, ct.c_int, ct.c_int, wt.UINT]
        if not self.overlay_visible:
            # Set the native style before showing. Tk must not take keyboard focus.
            hwnd = self.exclude_from_capture(self.overlay)
            set_style(hwnd, -20, get_style(hwnd, -20) | 0x08000080)
            self.overlay.deiconify()
            self.overlay_visible = True
            hwnd = self.exclude_from_capture(self.overlay)
            set_style(hwnd, -20, get_style(hwnd, -20) | 0x08000080)
        else:
            hwnd = user.GetAncestor(self.overlay.winfo_id(), 2) or self.overlay.winfo_id()
        left, top, right, bottom = display.bounds
        x = max(left, min(rect.right, right) - self.overlay.winfo_reqwidth() - 12)
        y = max(top, min(rect.top + 12, bottom - self.overlay.winfo_reqheight()))
        user.SetWindowPos(hwnd, -1, x, y, 0, 0, 0x0011)  # TOPMOST, NOSIZE | NOACTIVATE

    def poll_events(self):
        while True:
            try:
                event, value = self.events.get_nowait()
            except Empty:
                break
            if event == "launcher":
                self.root.deiconify()
                self.tabs.select(0)
                self.root.lift()
                self.home.goal.focus_set()
                self.home.goal.selection_range(0,"end")
            elif event == "conflict" and value is None:
                self.status.set("Ctrl+Alt+空格被占用，请从主窗口打开工作台。")
            elif event == "conflict":
                self.status.set(f"Ctrl+Alt+F{value} 注册失败，可能已被其他程序占用。")
            elif not self.busy and event == "bind":
                self.bind(value)
            elif not self.busy and event == "capture" and value == self.windows.foreground():
                self.capture()
        self.root.after(40, self.poll_events)

    def bind(self, hwnd):
        window = self.windows.bind(hwnd)
        if not window or window.pid == os.getpid() or self.windows.foreground() != hwnd:
            self.status.set("请在目标游戏的窗口保持前台，再按绑定快捷键。")
            return
        self.window = window
        identity = self.research.registry.identify(window.executable, self.windows.process_path(window))
        self.bound_identity = identity
        self.capture_group = identity.game_id if identity else Path(window.executable).stem.casefold()
        self.set_chat_game(identity)

    def select_game(self, identity):
        if self.busy:
            self.status.set("截图进行中，请结束后切换游戏。")
            return
        window = self.window
        if window and not self.bound_identity and identity and messagebox.askyesno(
            "关联当前窗口",
            f"把未识别的 {self.window.executable} 标记为「{identity.name}」？选择否时仅切换对话。",
            parent=self.chat.window or self.root,
        ) and self.window == window and not self.busy:
            self.bound_identity = identity
            self.capture_group = identity.game_id
            self.research.registry.bind_process(identity, window.executable, self.windows.process_path(window))
        self.set_chat_game(identity)

    def set_chat_game(self, identity):
        self.identity = identity
        self.game_id = identity.game_id if identity else (self.capture_group if not self.bound_identity else None)
        self.game_id = self.game_id or "未分类"
        self.session.cancel_fallback()
        self.approved = None
        name = self.bound_identity.name if self.bound_identity else "未识别游戏"
        process = f" · {self.window.executable}（PID {self.window.pid}）" if self.window else " · 尚未绑定窗口"
        self.target.set(name + process)
        self.status.set("可以按截图快捷键。" if self.window else "可先文字对话，进入游戏后再绑定窗口。")
        self.refresh_games(self.game_id)
        self.chat.update_game(self.identity, self.game_id)

    def open_chat(self, evidence=None):
        self.chat.open(self.identity, self.game_id or "未分类", evidence)
        self.exclude_from_capture(self.chat.window)

    def capture(self):
        if self.busy or not self.window:
            return
        approved = self.approved
        self.approved = None
        self.busy = True
        self.hide_overlay()
        if approved:
            if self.chat.window:
                self.chat.window.withdraw()
            self.root.iconify()
            self.root.update_idletasks()
            job = self.worker.submit(self.session.capture_display, approved)
        else:
            job = self.worker.submit(self.session.capture_window, self.capture_group, self.window)
        self.status.set("正在获取一帧画面…")
        self.root.after(60, self.finish, job)

    def finish(self, job):
        if not job.done():
            self.root.after(60, self.finish, job)
            return
        try:
            result = job.result()
            if result.status == "saved":
                self.refresh_games(self.capture_group)
                self.rows.selection_set(result.capture_id)
                self.rows.see(result.capture_id)
                self.status.set("截图已保存到本机图库。")
            elif result.offer:
                state = self.windows.inspect(result.offer.window)
                if state and state.foreground and state.display == result.offer.display and messagebox.askyesno(
                    "确认截取显示器",
                    f"{result.detail}\n\n截取 {result.offer.display.name} 的整屏？"
                    "画面可能包含通知和其他覆盖层。\n"
                    f"同意后请在 30 秒内回到同一游戏，按 {self.key} 完成截图。",
                    parent=self.root,
                ):
                    self.approved = self.session.approve_display(result.offer)
                    self.status.set(f"请回到游戏，再按 {self.key}。" if self.approved
                                    else "确认已过期，请重新截图。")
                else:
                    self.session.cancel_fallback()
                    self.status.set("显示器截图已取消，未保存画面。")
            else:
                self.status.set(result.detail)
        except Exception as error:
            self.status.set(f"截图未保存：{error}")
        finally:
            self.busy = False

    def refresh_games(self, selected=None):
        values = sorted(set(self.library.games()) | {"未分类"} |
                        {group for group in (self.game_id, self.capture_group) if group})
        self.game["values"] = values
        self.game.set(selected or self.game.get() or "未分类")
        self.refresh()

    def refresh(self):
        self.rows.delete(*self.rows.get_children())
        self.thumbnail.configure(image="")
        self.thumbnail.image = None
        labels = {"window": "游戏窗口", "display": "整台显示器", "import": "手动导入"}
        for record in self.library.recent(self.game.get()):
            date = record["captured_at"][:19].replace("T", " ")
            self.rows.insert("", "end", iid=record["capture_id"],
                             values=(date + " UTC", labels[record["source"]],
                                     f'{record["width"]} × {record["height"]}'))

    def preview(self, _event):
        from PIL import Image, ImageTk

        selected = self.rows.selection()
        if not selected:
            return
        record = self.library.get(self.game.get(), selected[0])
        if record:
            with Image.open(BytesIO(record["image"])) as image:
                image.thumbnail((510, 290))
                thumbnail = ImageTk.PhotoImage(image)
            self.thumbnail.configure(image=thumbnail)
            self.thumbnail.image = thumbnail

    def copy_id(self):
        selected = self.rows.selection()
        if selected:
            self.root.clipboard_clear()
            self.root.clipboard_append(selected[0])
            self.status.set("已复制截图 ID。")

    def ask_about_image(self, remember=False):
        selected = self.rows.selection()
        if not selected:
            self.status.set("请先在图库里选一张截图。")
            return
        group, capture_id = self.game.get(), selected[0]
        if remember:
            self.screenshot_panel.start_memory(group, capture_id)
            return
        game = self.catalog.identify(group)
        if group != (self.game_id or "未分类") and (game is None or game != self.identity):
            if self.window is None and game:
                self.set_chat_game(game)
            else:
                self.status.set("截图属于另一个图库。请先从「游戏对话」切换当前游戏。")
                return
        self.open_chat(ScreenshotEvidence(group, capture_id))

    def export_image(self):
        selected = self.rows.selection()
        if not selected:
            return
        record = self.library.get(self.game.get(), selected[0])
        if record:
            export_capture(self.root, record, self.status)

    def import_image(self):
        path = filedialog.askopenfilename(parent=self.root, filetypes=[("截图", "*.png *.jpg *.jpeg *.webp")])
        if not path:
            return
        try:
            with Path(path).open("rb") as file:
                image = file.read(MAX_IMAGE_BYTES + 1)
            capture_id = self.library.save(self.game.get(), "import", image)
            self.refresh()
            self.rows.selection_set(capture_id)
            self.status.set("原图已导入当前图库。")
        except (OSError, ValueError) as error:
            self.status.set(f"导入失败：{error}")

    def close(self):
        self.stopping.set()
        self.worker.shutdown(wait=False, cancel_futures=True)
        self.screenshot_panel.close()
        self.research.close()
        self.root.destroy()


def main():
    parser = argparse.ArgumentParser(description="Windows 游戏截图与本机图库")
    parser.add_argument("--capture-fkey", type=int, choices=[n for n in range(1, 25) if n not in (11, 12)],
                        default=9)
    args = parser.parse_args()
    if sys.platform != "win32":
        parser.exit(1, "游戏截图需要交互式 Windows 桌面会话。\n")
    ct.windll.user32.SetProcessDpiAwarenessContext(ct.c_void_p(-4))
    try:
        from tkinterdnd2 import TkinterDnD
    except ImportError:
        root = tk.Tk()
    else:
        try:
            root = TkinterDnD.Tk()
        except (RuntimeError,tk.TclError):
            if tk._default_root is not None:
                tk._default_root.destroy()
            root = tk.Tk()
    data = Path(os.environ["LOCALAPPDATA"]) / "ICTAgent" / "game-captures.sqlite3"
    CaptureApp(root, CaptureLibrary(data), args.capture_fkey)
    root.mainloop()


if __name__ == "__main__":
    main()
