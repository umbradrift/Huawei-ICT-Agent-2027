"""Desktop operator UI. No implicit screen capture, window switching or task resumption."""
import ctypes as ct
import os
import sqlite3
from queue import Empty, SimpleQueue
from threading import Event
import tkinter as tk
from tkinter import messagebox, simpledialog, ttk
from .everyday.software import guide, tutorial
from .game_research_service import brave_search
from tkinter.scrolledtext import ScrolledText

from .desktop_forms import chat_endpoint
from .companion.learning import Learning
from .desktop_operator import Halt, Outcome, model_step, run
from .desktop_experience import Experience
from .memory_history import feedback, mark_used
from .experience_panel import confirm_lesson, show_history
from .screenshot_assistant import Endpoint, configured_memory
from .windows_operator import Operator, app_identity, bind

MODES = {"preview": "只预览下一步", "step": "确认后执行一步", "guided": "连续协助 · 逐步确认"}
TITLES = {"preview": "待操作预览 · 未执行", "done": "模型判断已完成 · 请核对",
          "ask": "请接管或补充信息", "limit": "已暂停", "step": "单步结束", "stopped": "已停止"}


class OperatorPanel:
    def __init__(self, owner, services, question=""):
        self.service = services
        self.app = self.trail = None
        self.completed_task = ""
        self.target = None
        self.running = False
        self.stop = Event()
        self.events = SimpleQueue()
        w = self.window = tk.Toplevel(owner)
        w.title("桌面操作助手 · 一次只操作一个窗口")
        w.geometry("930x665")
        w.minsize(765, 575)
        w.protocol("WM_DELETE_WINDOW", self.close)
        w.bind("<Destroy>", lambda e: self.stop.set() if e.widget is w else None)
        ttk.Label(w, text="1  绑定应用窗口", padding=(14, 8)).pack(anchor="w")
        line = self.row()
        self.button(line, "3 秒后绑定前台窗口", self.begin_bind)
        self.bound = tk.StringVar(w, "点击后切到目标窗口。只选普通应用，避开终端、登录和支付界面。")
        ttk.Label(line, textvariable=self.bound, wraplength=540).pack(side="left", padx=8)
        ttk.Label(w, text="2  说明目标，例如「展开左侧的显示设置，找到缩放选项后停下」",
                  padding=(14, 6)).pack(anchor="w")
        self.goal = tk.Text(w, height=3, wrap="word", padx=8, pady=5)
        self.goal.pack(fill="x", padx=14)
        self.goal.insert("1.0", question)
        line = self.row()
        self.mode = ttk.Combobox(line, state="readonly", values=list(MODES.values()), width=24)
        self.mode.current(0)
        self.mode.pack(side="left", padx=4)
        self.images = tk.BooleanVar(w, False)
        ttk.Checkbutton(line, text="允许申请单窗口截图（每张单独确认）", variable=self.images).pack(side="left", padx=8)
        line = self.row()
        self.recall = tk.BooleanVar(w, False)
        ttk.Checkbutton(line, text="参考已保存的操作经验", variable=self.recall).pack(side="left", padx=4)
        self.save_button = ttk.Button(line, text="确认成功并保存经验", state="disabled", command=self.remember)
        self.save_button.pack(side="left", padx=4)
        self.button(line, "管理本机经验", self.history)
        line = self.row()
        self.button(line, "本机控件与引导", lambda: self.start(True))
        self.button(line, "查软件教程", self.tutorial)
        self.button(line, "开始任务", lambda: self.start(False))
        self.button(line, "停止 · F8", self.cancel)
        self.learning = Learning(self)
        line = self.row()
        for label, method in [("示范一步","begin"), ("保存示范","save"), ("试用后保存手册","keep"), ("查看或移除手册","manuals")]:
            self.button(line,label,lambda m=method:self.learning.guard(getattr(self.learning,m)))
        self.status = tk.StringVar(w, "开始或确认动作后，请切回目标窗口。按 F8 停止后续步骤。")
        ttk.Label(w, textvariable=self.status, wraplength=700, padding=(14, 5)).pack(anchor="w")
        self.output = ScrolledText(w, wrap="word", padx=10, pady=8, height=10, state="disabled")
        self.output.pack(fill="both", expand=True, padx=14, pady=6)
        self.log("默认只预览。控件名称也可能包含隐私，建议先在本机查看。"
                 "仅在勾选后检索经验，保存前需再次确认。停止不会撤销已执行的动作。")
        w.after(60, self.poll)

    def row(self):
        frame = ttk.Frame(self.window, padding=(10, 5))
        frame.pack(fill="x")
        return frame

    @staticmethod
    def button(row, text, command):
        ttk.Button(row, text=text, command=command).pack(side="left", padx=4)

    def log(self, text):
        self.output.configure(state="normal")
        self.output.insert("end", text + "\n\n")
        self.output.see("end")
        self.output.configure(state="disabled")

    def tutorial(self):
        if not self.target or self.running or self.service.busy:
            self.status.set("先绑定软件窗口，并等待上一次操作结束。")
            return
        hint, query = guide(self.target.executable, self.goal.get("1.0", "end"))
        self.log(hint)
        if self.app and self.app.version:
            query += " " + self.app.version
        key = os.environ.get("ICT_BRAVE_SEARCH_KEY", "").strip()
        if not key:
            self.status.set("当前仅本机引导。联网查教程需要搜索和搜索审核配置。")
            return
        try:
            audit = Endpoint.configured("ICT_SEARCH_AUDIT")
        except ValueError as exc:
            self.status.set(str(exc))
            return
        query = simpledialog.askstring("核对公开搜索词", "可追加功能名称。仅将此搜索词发给 Brave，"
            f"结果发往 {audit.base} 审核。不要包含文件名和私人信息。", initialvalue=query, parent=self.window)
        if query and 0 < len(query.strip()) <= 180:
            app, learning = self.app, self.learning
            learning.draft = None
            self.service.submit(lambda: tutorial(query, lambda q: brave_search(q, key), audit.chat_text),
                                lambda text: learning.receive(app,query,text))

    def cancel(self):
        self.stop.set()
        self.status.set("已请求停止。已发送的调用可能仍在返回，已执行的操作不会自动撤销。")

    def close(self):
        self.stop.set()
        if self.running:
            self.status.set("等待当前调用结束，请关闭未处理的审查对话框。")
        else:
            self.window.destroy()

    def poll(self):
        if self.running and os.name == "nt" and ct.windll.user32.GetAsyncKeyState(0x77) & 0x8000:
            self.cancel()
        while not self.events.empty():
            try:
                text = self.events.get_nowait()
            except Empty:
                break
            if not self.stop.is_set():
                self.status.set(text)
        self.window.after(60, self.poll)

    def remember(self):
        if not self.running:
            confirm_lesson(self.window, self.service, self.trail, self.completed_task)

    def history(self):
        if self.running or self.service.busy or not self.app:
            self.status.set("请先绑定可识别的程序，等待当前任务结束。")
            return
        show_history(self.window, self.service, self.app)

    def clear_lesson(self):
        self.trail = None
        self.completed_task = ""
        self.save_button.configure(state="disabled")

    def begin_bind(self):
        if self.running:
            return
        self.stop.clear()
        self.running = True
        self.learning = Learning(self)
        self.target = self.app = None
        self.clear_lesson()

        def tick(n):
            if self.stop.is_set():
                self.bound.set("已取消绑定。")
                self.running = False
            elif n:
                self.bound.set(f"{n} 秒后绑定，请切到目标窗口…")
                self.window.after(1000, lambda: tick(n-1))
            else:
                self.running = False
                try:
                    self.target = bind()
                    w = self.target
                    try:
                        self.app = app_identity(w)
                    except (OSError, Halt):
                        self.app = None
                    version = self.app.version if self.app and self.app.version else "版本未知，本次不学习"
                    self.bound.set(f"{w.executable} · {version} · PID {w.pid} · HWND {w.hwnd}")
                    self.status.set("已绑定。可切回助手检查控件或开始任务。")
                except (Halt, OSError) as exc:
                    self.bound.set(str(exc))
        tick(3)

    def start(self, local):
        if self.running or self.service.busy or not self.target:
            self.status.set("请先绑定目标窗口，并等待当前任务结束。")
            return
        goal = self.goal.get("1.0", "end-1c").strip()
        mode = list(MODES)[self.mode.current()]
        images = self.images.get()
        window, app = self.target, self.app
        embedding = None
        extra = ""
        if not local:
            if not 1 <= len(goal) <= 1000:
                self.status.set("请输入 1 至 1000 字的任务。")
                return
            try:
                endpoint = Endpoint.configured("ICT_VISION") if images else chat_endpoint()
                if self.recall.get() and app and app.version:
                    try:
                        embedding = Endpoint.configured("ICT_EMBEDDING")
                    except ValueError:
                        extra = "\n未配置向量端点，本次跳过经验检索。"
                    else:
                        extra = (f"\n启用经验检索。相似匹配可能向 {embedding.base} 发送任务描述生成向量。"
                                 "聊天模型可看到匹配的经验标题、选中经验的当前步骤提示及备注。本机记录经验使用次数。")
            except ValueError as exc:
                self.status.set(str(exc))
                return
            if not messagebox.askyesno("授权本次任务", f"{self.bound.get()}\n{MODES[mode]}\n\n"
                f"接收端 {endpoint.base}\n向模型发送任务描述、当前及后续界面的控件名称、类型、状态、"
                "可用动作和必要的操作反馈。控件名称中可能有文件名或个人资料。"
                "不会主动读取编辑框的值。请勿包含敏感内容。"
                + extra + ("\n若模型申请截图，会先展示图片供你确认。" if images else "\n本次不允许截图。")
                + "\n\n确认后请切回绑定的目标窗口。", parent=self.window, default="no"):
                return
        self.clear_lesson()
        self.stop.clear()
        self.running = True
        self.status.set("请在 20 秒内切回目标窗口。")
        learning = None
        local_guide = ""
        self.log("开始本机检查。" if local else f"开始任务 · {MODES[mode]}")

        def stopped():
            return self.stop.is_set() or self.service.reviews.closed.is_set()

        def work():
            nonlocal learning, local_guide
            try:
                adapter = Operator(window, stopped, self.events.put)
                adapter.resume()
                if local:
                    view = adapter.observe()
                    lines = [f"{i}  {c['role']}  {c['name']}  {c['state']}  {', '.join(c['actions'])}"
                             for i, c in enumerate(view["controls"], 1)]
                    if view["private"] or view["limited"]:
                        lines.append("存在敏感项或列表不完整，禁止视觉补充。")
                    elif not stopped():
                        from .desktop_experience import safe_name
                        controls = [c for c in view["controls"] if safe_name(c["name"])]
                        local_guide = guide(window.executable, goal, controls)[0]
                        lines.insert(0, local_guide)
                    return Outcome("local", "\n".join(lines) or "无可读控件。", ())
                if app and app.version:
                    try:
                        if app_identity(window) == app:
                            store = configured_memory(self.service.memory_path, embedding) if embedding else None
                            learning = Experience(app, store)
                    except (Halt, OSError, ValueError, sqlite3.Error):
                        self.events.put("经验不可用，本次仅按实时界面规划。")
                return run(goal, adapter, lambda payload, frame: model_step(endpoint, payload, frame),
                           self.service.reviews.reviewer(endpoint), mode=mode, vision=images,
                           stopped=stopped, report=self.events.put, experience=learning)
            except Exception as exc:
                return Outcome("stopped", str(exc) if isinstance(exc, (Halt, OSError, ValueError))
                               else "任务未能继续，请核对当前窗口。", ())

        def done(result):
            self.running = False
            self.poll_remaining()
            title = TITLES.get(result.status, "本机控件 · 未发送")
            self.status.set(title)
            if (local and app and app.version and local_guide and not stopped() and result.status=="local"):
                self.learning.draft = f"{app.name} {app.version}\n来源 · 内置引导与本机可见控件\n{local_guide}"
                self.log("已生成本机临时手册，可在亲自试用后保存。")
            if learning and learning.used_id:
                try:
                    key, run_id = learning.used_id, learning.run_id
                    mark_used(self.service.memory_path, [key], run_id)
                    if not stopped() and self.window.winfo_exists():
                        answer = messagebox.askyesnocancel("核对本次经验", "这条历史操作经验对完成任务有帮助吗？"
                            "选择取消可跳过评价。", parent=self.window, default="cancel")
                        if answer is not None:
                            feedback(self.service.memory_path, key, run_id, answer)
                except (ValueError, sqlite3.Error):
                    self.log("这条经验已变化或不可用，未更新统计。")
            if (learning and learning.finished and not stopped() and result.status in ("step", "done")):
                if learning.records and not learning.reason:
                    self.trail, self.completed_task = learning, goal
                    self.save_button.configure(state="normal")
                    self.log("若已确认目标达成，可在开始下一任务前保存本次操作经验。")
                elif learning.reason:
                    self.log("本次不生成经验。" + learning.reason)
            if result.image:
                from io import BytesIO
                from PIL import Image, ImageTk
                preview = tk.Toplevel(self.window)
                preview.title("红圈为拟点击位置 · 仅预览")
                with Image.open(BytesIO(result.image)) as img:
                    img.thumbnail((int(.85*preview.winfo_screenwidth()), int(.75*preview.winfo_screenheight())))
                    preview.frame = ImageTk.PhotoImage(img, master=preview)
                ttk.Label(preview, image=preview.frame).pack()
            self.log("\n".join([*result.steps, title, result.answer]))
        self.service.submit(work, done)

    def poll_remaining(self):
        while not self.events.empty():
            self.events.get_nowait()
