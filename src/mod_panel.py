"""Prism companion panel. The user owns all execution controls."""
from contextlib import closing
import json
import sqlite3
from pathlib import Path
import re
import tkinter as tk
from tkinter import filedialog, messagebox, ttk
from uuid import uuid4

from .browser_panel import browser_auditor
from .desktop_forms import chat_endpoint, structured
from .memory_selection import Memory
from .mods.agent import Planner, PROMPT
from .mods.catalog import Modrinth
from .mods.diagnostics import launch, observe, compare_sessions
from .performance_tuning import TuningLog
from .mods.prism import Prism
from .mods.pack import export_pack, import_pack
from .mods.task import Journal, ModTask
from .screenshot_assistant import Endpoint, configured_memory
from .search_audit import SearchAuditAgent


def mod_request(text):
    return bool(re.search(r"^/mods?\s|(?:安装|装个|加个|装上|帮我装|修复|排查|更新|添加).{0,80}(?:mod|模组)"
                          r"|(?:mod|模组).{0,30}(?:安装|冲突|修复)", text, re.I)
                and not any(q in text for q in ("怎么", "如何", "？", "?")))


def describe(plan):
    lines = ["原实例保留 · 创建独立副本 · 不复制存档、账号或启动脚本",
             f"Minecraft {plan['runtime']['minecraft']}  /  Fabric {plan['runtime']['fabricloader']}",
             f"预计副本大小 {plan['bytes'] / 1024**2:.2f} MiB    方案 {plan['revision'][:10]}"]
    for a in plan["added"]:
        kind = "前置" if a["dependency"] else "新增"
        lines.append(f"{kind}  {a['mod']}  {a['fabric_version']}  ·  Modrinth {a['project']} / {a['version']}")
    lines.extend("仅在副本停用  " + k for k in plan["disabled"])
    lines.extend(f"配置  {p['file']} / {p['field']}  {p['before']} → {p['value']}" for p in plan["patches"])
    if not (plan["added"] or plan["disabled"] or plan["patches"]):
        lines.append("无需变更。")
    lines.extend("注意  " + w for w in plan["warnings"])
    lines.append("已检查声明依赖。启动、实际功能和帧率需另行验证。")
    return "\n".join(lines)


def mod_memory(task):
    if not task.published:
        raise ValueError("请先生成副本")
    names = [a["mod"] + " " + a["fabric_version"] for a in task.plan["added"]]
    return Memory(uuid4().hex, "我的世界 · Fabric 副本 · " + ("、".join(names[:3]) or "调整配置"),
                  f"原实例 {task.adapter.root.name} 保留。已创建 {task.published}。"
                  f"新增 {names}；副本停用 {task.plan['disabled']}。仅记录文件变更，未确认实际游玩效果。")


class ModPanel:
    def __init__(self, owner, service, request=""):
        self.service = service
        self.task = None
        self.shown = None
        self.window = w = tk.Toplevel(owner)
        w.title("MOD 助手 · Minecraft Java / Prism / Fabric")
        w.minsize(720, 440)
        self.journal = Journal(service.library.path.parent / "mod-tasks")
        self.source = tk.StringVar(w, "选择含 mmc-pack.json 的实例目录")
        self.request = tk.StringVar(w, request)
        self.memory = tk.BooleanVar(w, False)
        row = ttk.Frame(w)
        row.pack(fill="x", padx=10, pady=8)
        ttk.Button(row, text="选择原实例", command=self.choose).pack(side="left")
        ttk.Label(row, textvariable=self.source, wraplength=520).pack(side="left", padx=8)
        ttk.Label(w, text="输入自然语言需求，或输入 Modrinth 项目标识直接预览，例如 sodium,modmenu").pack(anchor="w", padx=10)
        ttk.Entry(w, textvariable=self.request).pack(fill="x", padx=10, pady=6)
        options = ttk.Frame(w)
        options.pack(fill="x", padx=10)
        ttk.Checkbutton(options, text="允许本轮 AI 参考相关记忆标题", variable=self.memory).pack(side="left")
        self.output = tk.Text(w, width=90, height=19, wrap="word", state="disabled")
        self.output.pack(expand=True, fill="both", padx=10, pady=6)
        for group in (
            [("查看依赖", self.dependencies), ("导入 .mrpack", self.import_file), ("导出所选 MOD 组合", self.export_file), ("对比两次性能采样", self.performance)],
            [("AI 规划 / 复诊", self.plan), ("直接预览", self.direct), ("恢复上次任务", self.resume),
             ("任务日志", self.history), ("保存记忆", self.remember)],
            [("确认创建副本", self.apply), ("启动副本测试", self.launch),
             ("分析启动日志", self.logs), ("回退并归档副本", self.rollback)],
        ):
            row = ttk.Frame(w)
            row.pack(fill="x", padx=10, pady=3)
            for label, fn in group:
                ttk.Button(row, text=label, command=lambda action=fn: self.click(action)).pack(side="left", padx=2)
        ttk.Label(w, textvariable=service.status, wraplength=700).pack(anchor="w", padx=10, pady=5)

    def click(self, action):
        if self.service.busy:
            return
        try:
            if action not in (self.choose, self.resume) and not self.task:
                raise ValueError("请先选择原实例")
            action()
        except (ValueError, OSError, KeyError) as exc:
            self.show(str(exc))

    def submit(self, worker, callback):
        def finish(result):
            if self.window.winfo_exists():
                callback(result)
        self.service.submit(worker, finish)
        self.service.status.set("正在处理 MOD 任务…")

    def show(self, text):
        self.output.configure(state="normal")
        self.output.delete("1.0", "end")
        self.output.insert("1.0", text)
        self.output.configure(state="disabled")

    def confirm(self, text):
        return messagebox.askyesno("MOD 助手", text, parent=self.window)

    def choose(self):
        path = filedialog.askdirectory(parent=self.window, mustexist=True, title="选择 Prism 实例目录")
        if not path:
            return
        self.task = self.shown = None
        self.source.set(path)
        self.submit(lambda: Prism(path), self.load)

    def load(self, adapter, task_id=None):
        def ready(task):
            self.task, self.shown = task, None
            if task.paused:
                self.request.set(task.paused["request"])
                self.show("已恢复暂停的任务。点击 AI 规划可按上次记录继续。")
            elif task.published:
                self.show("已创建独立副本 " + task.published + "\n" + describe(task.plan))
            elif task.plan:
                self.result(task.plan)
            else:
                self.show(f"检测到 {task.snapshot.runtime}，已有 {len(task.snapshot.jars)} 个 MOD。")
        self.submit(lambda: ModTask(adapter, Modrinth(), self.journal, task_id), ready)

    def resume(self):
        if not self.task:
            raise ValueError("请先选择对应原实例")
        adapter = self.task.adapter
        history = self.journal.tasks(adapter.root)
        if not history:
            raise ValueError("没有可恢复的任务")
        dialog = tk.Toplevel(self.window)
        dialog.title("选择历史任务")
        options = tk.Listbox(dialog, width=80)
        options.pack(fill="both", expand=True)
        for key, label in history:
            options.insert("end", label)
        def restore():
            if options.curselection() and not self.service.busy:
                key = history[options.curselection()[0]][0]
                dialog.destroy()
                if self.task.adapter.root == adapter.root:
                    self.load(adapter, key)
        ttk.Button(dialog, text="恢复选中任务", command=restore).pack()

    def result(self, data):
        self.shown = None
        if "question" in data:
            self.show(data["question"])
        else:
            self.shown = data["revision"]
            self.show(describe(data))

    def dependencies(self):
        plan = self.task.plan
        if not plan:
            raise ValueError("请先生成方案")
        labels = {r["project"]: r["mod"] + " " + r["fabric_version"] for r in plan["artifacts"]}
        links = []
        for key, edges in plan["edges"].items():
            links.append(labels[key])
            for kind, dep, version in edges:
                desc = "需要" if kind == "required" else "互斥"
                links.append(f"    {desc}  {labels.get(dep, dep)}" + (f"（指定版本 {version}）" if version else ""))
        self.service.show_text("Modrinth 依赖关系", "\n".join(links) or "此次未添加模组", parent=self.window)

    def import_file(self):
        path = filedialog.askopenfilename(parent=self.window, filetypes=[("Modrinth", "*.mrpack")])
        if not path or not self.confirm("向 Modrinth 核对版本与校验值，下载到本地缓存，仅生成预览？"):
            return
        self.shown = None
        adapter = self.task.adapter
        def work():
            task = ModTask(adapter, Modrinth(), self.journal)
            return task, import_pack(task, Path(path))
        self.submit(work, self.new_result)

    def export_file(self):
        if not self.task.plan:
            raise ValueError("请先生成方案")
        path = filedialog.asksaveasfilename(parent=self.window, defaultextension=".mrpack",
                                            filetypes=[("Modrinth", "*.mrpack")])
        if path and self.confirm("只导出本次选择的 MOD 及前置的下载清单。不会导出其他旧 MOD、配置、日志和存档。请用新文件名。"):
            self.submit(lambda: export_pack(self.task, Path(path)),
                        lambda dest: self.service.status.set(f"已导出 {dest}"))

    def direct(self):
        goals = {x.strip(): None for x in re.split("[,， ]+", self.request.get()) if x.strip()}
        if not goals or not all(re.fullmatch("[a-zA-Z0-9_-]{1,90}", k) for k in goals):
            raise ValueError("直接预览请输入项目短名或 ID，多个用逗号分隔")
        if self.confirm("向 Modrinth 查询这些项目及前置，下载并校验到缓存。不调用大模型。"):
            self.shown = None
            adapter = self.task.adapter
            def work():
                task = ModTask(adapter, Modrinth(), self.journal)
                return task, task.preview(goals)
            self.submit(work, self.new_result)

    def new_result(self, output):
        self.task, data = output
        self.result(data)

    def plan(self):
        old = self.task
        text = self.request.get().strip()
        if not text:
            raise ValueError("请填写需求")
        endpoint = chat_endpoint()
        reviewer = browser_auditor(endpoint)
        embedding = Endpoint.configured("ICT_EMBEDDING") if self.memory.get() else None
        notice = (f"最多 12 轮。向 {endpoint.base} 发送需求、版本、按需读取的模组和配置字段、"
                  "数值及上次任务的诊断摘要。公开检索词会交给 Modrinth，下载候选 JAR 至缓存。"
                  f"搜索审核端点 {reviewer.base}。不会发送存档或完整日志。")
        if embedding:
            notice += f"向 {embedding.base} 发送检索词，向规划模型提供最多 5 条相关游戏记忆标题。"
        if not self.confirm(notice):
            return
        self.shown = None
        def work():
            task = ModTask(old.adapter, Modrinth(), self.journal)
            if old.paused and old.paused.get("request") == text:
                task.paused = old.paused
            memory = []
            if embedding:
                store = configured_memory(self.service.memory_path, embedding)
                memory = [m.title for m in store.rank("我的世界 " + text)
                          if "我的世界" in m.title or "minecraft" in m.title.lower()][:5]
            previous = {k: old.plan[k] for k in ("goals", "versions")} if old.plan else None
            if previous:
                previous["mods"] = {r["project"]: r["mod"] for r in old.plan["artifacts"]}
                previous["disabled"] = [old.snapshot.jars[k][0]["id"] for k in old.plan["disabled"]
                                        if k in old.snapshot.jars]
                previous["patches"] = old.plan["patches"]
            evidence = observe(old) if old.published else None
            planner = Planner(task, SearchAuditAgent(reviewer.chat_text))
            return task, planner.run(text, lambda ctx: structured(endpoint, PROMPT, ctx),
                                     evidence=evidence, previous=previous, memory=memory,
                                     review=self.service.reviews.reviewer(endpoint))
        self.submit(work, self.new_result)

    def apply(self):
        task, revision = self.task, self.shown
        if not revision or task.published:
            raise ValueError("请先生成或恢复未应用的预览")
        if self.confirm("确认按当前预览在原实例旁创建独立副本？请关闭游戏和启动器。原实例保持不变。"):
            self.submit(lambda: task.apply(revision), lambda path: self.show(
                f"已创建 {path}。重新打开 Prism 后可选择该实例。\n第三方 MOD 可执行代码，副本不是系统沙箱。"))

    def launch(self):
        task = self.task
        if not task.published:
            raise ValueError("请先生成副本")
        exe = filedialog.askopenfilename(parent=self.window, title="选择可信的 PrismLauncher.exe")
        if exe and self.confirm(f"使用 {exe} 启动 {task.published}？请确认它管理这个实例目录。"
                                "第三方 MOD 将在你的账号权限下运行，文件校验不保证安全。"):
            self.submit(lambda: launch(task, exe, task.published),
                        lambda pid: self.show(f"已向 Prism 发出启动请求（PID {pid}）。稍后可分析日志。"))

    def logs(self):
        self.submit(lambda: observe(self.task), lambda data: self.show(
            "渲染信号仅说明进入过渲染阶段。未确认进入存档或实际功能。\n" +
            json.dumps(data, indent=2, ensure_ascii=False)))

    def rollback(self):
        task = self.task
        if task.published and self.confirm(f"请先关闭游戏和启动器。将 {task.published} 整体移入实例目录旁的 "
                                           "ICT-Mod-Archive，保存副本中的新存档。继续使用原实例。"):
            self.submit(lambda: task.rollback(task.published), lambda p: self.show(f"已归档至 {p}"))

    def performance(self):
        if not self.task.published:
            raise ValueError("请先创建副本")
        tuning = TuningLog(self.service.library.path.with_name("performance.sqlite3"))
        with closing(sqlite3.connect(tuning.path)) as db:
            rows = db.execute("SELECT session,utc,state FROM tuning_events WHERE event='baseline' "
                              "ORDER BY rowid DESC LIMIT 100").fetchall()
        labels = {}
        for key, utc, blob in rows:
            state = json.loads(blob)
            label = f"{utc[:19]} UTC · {state['game']} · {state['scene']} · PID {state['pid']}"
            labels[label + " · " + key[:6]] = key
        if len(labels) < 2:
            raise ValueError("请先在游戏性能调优工具分别为原实例和副本采集同场景基线")
        dialog = tk.Toplevel(self.window)
        dialog.title("选择两次性能调优基线")
        choices = []
        for title in ("原实例", "副本"):
            ttk.Label(dialog, text=title).pack(anchor="w")
            choice = ttk.Combobox(dialog, values=list(labels), width=80, state="readonly")
            choice.pack()
            choices.append(choice)
        task = self.task
        def run():
            if any(not c.get() for c in choices):
                return
            try:
                result = compare_sessions(task, tuning, *(labels[c.get()] for c in choices))
                self.service.show_text("性能对比", json.dumps(result, ensure_ascii=False, indent=2),
                                       parent=self.window)
                dialog.destroy()
            except ValueError as exc:
                messagebox.showerror("无法比较", str(exc), parent=dialog)
        ttk.Button(dialog, text="确认同一游戏和场景，记录比较结果", command=run).pack()

    def history(self):
        self.service.show_text("本机任务记录", "\n".join(
            k + " " + json.dumps(v, ensure_ascii=False) for k, v in self.journal.events(self.task.task)),
            parent=self.window)

    def remember(self):
        memory = mod_memory(self.task)
        endpoint = Endpoint.configured("ICT_EMBEDDING")
        def save():
            configured_memory(self.service.memory_path, endpoint).save(memory)
            return memory.id
        self.service.review_memory(memory.title, memory.detail, endpoint, save, parent=self.window)
