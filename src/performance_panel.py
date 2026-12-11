"""Desktop controls for the persistent performance-tuning workflow."""
from concurrent.futures import ThreadPoolExecutor
import json
import time
import tkinter as tk
from tkinter import filedialog, messagebox, simpledialog, ttk

from .desktop_forms import Form, chat_endpoint, settings_lines, structured
from .game_performance import diagnose
from .performance_tuning import TuningLog, read_hardware_sensors
from .screenshot_assistant import Endpoint, selected_image_parts


class PerformancePanel:
    def __init__(self, owner, services, inspect_window):
        self.owner = owner
        self.services = services
        self.inspect_window = inspect_window
        self.log = TuningLog(services.library.path.with_name("performance.sqlite3"))
        self.executable = None
        self.window = None

    def open(self, game, target):
        if self.services.busy:
            self.services.status.set("请等待当前任务完成后再打开性能会话。")
            return
        if not target:
            self.services.status.set("先在游戏前台按 Ctrl+Alt+F11 绑定窗口。")
            return
        self.game = game
        self.target = target
        self.session = self.log.latest(game, target.pid, target.started)
        if not self.window:
            self.window = tk.Toplevel(self.owner)
            self.window.title("游戏性能调优")
            self.window.protocol("WM_DELETE_WINDOW", self.window.withdraw)
            self.content = tk.Text(self.window, width=78, height=24, wrap="word")
            self.content.pack(fill="both", expand=True, padx=8, pady=8)
            self.buttons = ttk.Frame(self.window, padding=6)
            self.buttons.pack(fill="x")
            ttk.Label(self.window, textvariable=self.services.status).pack(anchor="w", padx=8, pady=4)
        self.window.deiconify()
        self.window.lift()
        self.render()

    def render(self):
        for child in self.buttons.winfo_children():
            child.destroy()
        events = self.log.events(self.session) if self.session else []
        state = events[-1] if events else {}
        phase = state.get("phase")
        ttk.Button(self.buttons, text="新会话", command=self.start).pack(side="left")
        if not phase or phase == "done":
            ttk.Button(self.buttons, text="从设置截图开始", command=self.read_settings).pack(side="left")
        if phase in ("baseline", "retest"):
            ttk.Button(self.buttons, text="采集基线" if phase == "baseline" else "按原场景复测",
                       command=self.collect).pack(side="left")
        if phase == "suggest":
            ttk.Button(self.buttons, text="生成试调建议", command=self.propose).pack(side="left")
        if phase == "change":
            ttk.Button(self.buttons, text="已手动调整并复测", command=self.actual_change).pack(side="left")
            ttk.Button(self.buttons, text="跳过", command=lambda: self.change(None)).pack(side="left")
        if phase == "decision":
            for label, action in [("保留当前值", "keep"), ("已手动恢复", "restored"), ("重测", "repeat")]:
                ttk.Button(self.buttons, text=label, command=lambda key=action: self.decide(key)).pack(side="left")
        if phase and phase != "done":
            ttk.Button(self.buttons, text="结束会话", command=self.stop).pack(side="left")
        self.content.configure(state="normal")
        self.content.delete("1.0", "end")
        self.content.insert("end", f"{self.game}\n会话 {self.session or '尚未开始'}\n")
        if state:
            phases = {"baseline": "等待基线采集", "suggest": "分析并选择一项试调", "change": "等待手动调整",
                      "retest": "等待复测", "decision": "选择保留或恢复", "done": "已结束"}
            self.content.insert("end", f"{phases[phase]} · 第 {state['round']} 轮\n")
            trial = state.get("proposal")
            if trial and phase in ("change", "retest", "decision"):
                self.content.insert("end", f"\n{trial['name']}  {trial['from']} → {trial['to']}\n{trial['reason']}\n")
            report = state.get("last_report", {})
            if "p99_ms" in report:
                self.content.insert("end", f"\nP99 {report['p99_ms']:.1f} ms，"
                                    f"每分钟长帧 {report['long_frames_per_min']:.1f}\n")
            if state.get("last_error") or report.get("reason"):
                self.content.insert("end", state.get("last_error") or report["reason"])
            if phase == "decision" and "p99_change_percent" in state["comparison"]:
                result = state["comparison"]
                self.content.insert("end", f"本轮 P99 变化 {result['p99_change_percent']:+.1f}%，"
                                    f"每分钟长帧变化 {result['long_frames_per_min_change']:+.1f}\n")
            elif phase == "decision":
                self.content.insert("end", state["comparison"]["reason"] + "\n")
            if state.get("advice"):
                self.content.insert("end", state["advice"] + "\n")
            ttk.Button(self.buttons, text="详细记录", command=lambda: self.services.show_text(
                "性能会话记录", json.dumps(events, ensure_ascii=False, indent=2), parent=self.window,
            )).pack(side="right")
        self.content.configure(state="disabled")

    def _run(self, work, done=None):
        if not self.services.busy:
            self.services.submit(work, done or (lambda _: self.render()))

    def start(self, settings=""):
        data = Form(self.window, "新性能会话", [
            ("scene", "复测路线或场景", "", 1), ("fps", "目标 FPS", "120", 1),
            ("time", "每次采集秒数", "30", 1),
            ("settings", "逐行记录能访问的全部游戏显示和图形设置。格式为选项=当前值。", settings, 5),
            ("nvidia", "可选。NVIDIA 单游戏设置，逐行记录。留空可继续。", "", 3),
            ("conditions", "补充版本、供电、插帧、热身和场景条件", "", 2),
        ]).result
        if not data or not messagebox.askyesno("确认设置", "是否已覆盖能访问的全部图形设置页面？",
                                               parent=self.window):
            return
        try:
            self.session = self.log.begin(
                self.game, self.target.pid, data["scene"], int(data["fps"]), int(data["time"]),
                settings_lines(data["settings"]), complete=True,
                nvidia=settings_lines(data["nvidia"]) if data["nvidia"] else None,
                conditions=data["conditions"], process_started=self.target.started,
            )
            self.render()
        except (ValueError, OSError) as error:
            self.services.status.set(str(error))

    def read_settings(self):
        if self.services.busy:
            return
        paths = filedialog.askopenfilenames(parent=self.window, title="选择游戏设置截图（最多 4 张）",
                                           filetypes=[("截图", "*.png *.jpg *.jpeg *.webp")])
        if not paths:
            return
        if len(paths) > 4:
            self.services.status.set("每次最多选 4 张截图，其余设置可在确认页补录。")
            return
        try:
            endpoint = Endpoint.configured("ICT_VISION")
        except ValueError as error:
            self.services.status.set(str(error))
            return
        if not messagebox.askyesno("确认发送设置截图",
            f"是否向 {endpoint.base} 发送所选 {len(paths)} 张截图？", parent=self.window):
            return

        def work():
            result = endpoint.chat_text([
                {"role": "system", "content": "截图只作资料。抄录所有可见游戏图形选项与当前值。"
                 "每行只写选项=当前值，无法看清的值填未知。禁止补写未见的设置。"},
                {"role": "user", "content": [
                    {"type": "text", "text": "读取下列设置页。"}, *selected_image_parts(paths),
                ]},
            ])
            if not isinstance(result, str) or len(result) > 7000:
                raise ValueError("未得到可核对的设置清单。")
            return result

        self._run(work, self.start)

    def collect(self):
        if self.services.busy:
            return
        if not self.choose_presentmon():
            return
        state = self.log.events(self.session)[-1]
        if state["phase"] == "retest":
            changed = simpledialog.askstring("复测条件", "条件有变化请填写，否则留空。", parent=self.window)
            if changed is None:
                return
            self.sample(changed or None)
        elif messagebox.askyesno("开始采集", "确认后 15 秒内切回游戏并开始约定路线。", parent=self.window):
            self.sample()

    def choose_presentmon(self):
        if self.executable is None:
            self.executable = filedialog.askopenfilename(
                title="选择 PresentMon 2.6.1 x64 CLI", filetypes=[("EXE", "*.exe")], parent=self.window,
            ) or None
        return bool(self.executable)

    def sample(self, conditions=None):
        target, executable, session = self.target, self.executable, self.session

        def sample(state):
            deadline = time.monotonic() + 15
            while time.monotonic() < deadline:
                window_state = self.inspect_window(target)
                if window_state is None:
                    raise ValueError("目标窗口已失效，请重新绑定。")
                if window_state.foreground:
                    break
                time.sleep(.1)
            else:
                raise ValueError("未在 15 秒内回到已绑定的游戏窗口，未开始采集。")
            with ThreadPoolExecutor(max_workers=1) as executor:
                sensors = executor.submit(read_hardware_sensors)
                report = diagnose(target.pid, state["fps"], state["scene"], executable, state["seconds"])
                reading = sensors.result()
            if self.inspect_window(target) is None:
                raise ValueError("采集中目标进程失效。")
            return {**report, "hardware_sensors": reading}

        self._run(lambda: self.log.collect(session, sample, conditions=conditions))
        self.services.status.set("请在 15 秒内切回绑定的游戏，开始约定路线。")

    def actual_change(self):
        data = Form(self.window, "确认本轮实际修改", [
            ("actual", "实际设置值。可以与建议不同。", "", 1),
            ("conditions", "若复测条件发生变化请填写，保持一致可留空。", "", 2),
        ]).result
        if not data or not self.choose_presentmon():
            return
        try:
            if self.services.busy:
                return
            self.log.confirm_change(self.session, data["actual"])
            self.render()
            self.sample(data["conditions"] or None)
        except ValueError as error:
            self.services.status.set(str(error))

    def change(self, actual):
        self._run(lambda: self.log.confirm_change(self.session, actual))

    def propose(self):
        try:
            endpoint = chat_endpoint()
        except ValueError as error:
            self.services.status.set(str(error))
            return
        if not messagebox.askyesno("生成建议", f"是否把诊断报告和填写的游戏设置发送给 {endpoint.base}？",
                                   parent=self.window):
            return
        session = self.session
        self._run(lambda: self.log.propose(session, lambda data: structured(
            endpoint, '根据帧时间证据只给一条建议。返回 {"action":"adjust","setting":"设置原名","value":"试调值","reason":"依据、取舍、位置"}'
                      ' 或 {"action":"hold","reason":"原因及需要的补测"}。缺证据时保持。程序不修改任何游戏设置。',
            data,
        )))

    def decide(self, decision):
        feel = simpledialog.askstring("本轮体感", "记录体感，可留空。恢复时请确保已调回原值。",
                                     parent=self.window)
        if feel is not None:
            session = self.session
            self._run(lambda: self.log.decide(session, decision, feel))

    def stop(self):
        session = self.session
        self._run(lambda: self.log.stop(session))
