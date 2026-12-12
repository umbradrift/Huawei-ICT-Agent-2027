"""Host permissions and review for batch installs. Prism keeps its own instance workflow."""
import json
import os
from pathlib import Path
import tkinter as tk
from tkinter import filedialog, messagebox, simpledialog, ttk
import webbrowser

from .browser_panel import browser_auditor
from .desktop_forms import chat_endpoint, structured
from .game_research_service import brave_search
from .mod_panel import ModPanel
from .mods import adapt
from .mods.batch import Batch
from .mods.layouts import GAMES
from .mods.quick import GUIDE, Tools, describe, load_profile, manager_archive, save_profile, split_projects
from .mods.sources import external_page
from .search_audit import AuditedSearch, SearchAuditAgent


class QuickPanel:
    def __init__(self, owner, service, request="", game=None):
        self.service = service
        self.storage = service.library.path.parent / "mod-deployments"
        self.batch = self.plan = None
        self.files = ()
        self.window = w = tk.Toplevel(owner)
        w.title("MOD 助手 · 批量安装与恢复")
        self.labels = {"按目录识别": None, **{f"{name} · {k}": k for k, (name, _) in sorted(GAMES.items())}}
        self.choice = tk.StringVar(w, next((k for k, v in self.labels.items() if v == game), "按目录识别"))
        self.request = tk.StringVar(w, request)
        self.source = tk.StringVar(w, "选择包含游戏主程序的目录")
        self.online = tk.BooleanVar(w, False)
        row = self.row()
        box = ttk.Combobox(row, textvariable=self.choice, values=list(self.labels), state="readonly", width=40)
        box.pack(side="left")
        box.bind("<<ComboboxSelected>>", lambda _: self.reset())
        self.button(row, "选择游戏目录", self.choose)
        self.button(row, "适配陌生游戏", self.research)
        self.button(row, "Minecraft / Prism", lambda: ModPanel(w, service, self.request.get()))
        ttk.Label(w, textvariable=self.source, wraplength=720).pack(anchor="w", padx=12)
        ttk.Label(w, text="自然语言需求，或 Thunderstore 项目名、版本、链接（多个用逗号分隔）。本地安装可留空。").pack(anchor="w", padx=12)
        ttk.Entry(w, textvariable=self.request).pack(fill="x", padx=10)
        row = self.row()
        self.button(row, "选择多个 ZIP", self.choose_files)
        self.button(row, "清空已选", lambda: self.select(()))
        ttk.Checkbutton(row, text="允许本批次联网查包和补前置", variable=self.online).pack(side="left")
        self.button(row, "Nexus / 创意工坊", self.page)
        for controls in [
            [("安装预览", self.direct), ("更新预览", lambda: self.direct(True)), ("检查全部更新", self.updates), ("AI 处理", self.ai),
             ("检查文件", self.check), ("修复缺失", lambda: self.command("repair_missing"))],
            [("启用", lambda: self.manage("enable_mods")), ("停用", lambda: self.manage("disable_mods")),
             ("卸载", lambda: self.manage("uninstall_mods")), ("停用全部受管项", lambda: self.command("restore_vanilla")),
             ("历史方案", self.history), ("上次回滚预览", lambda: self.run(self.batch.engine.undo))],
            [("导出组合", self.export), ("导入组合", self.load), ("交给 MO2 / Vortex", self.manager),
             ("恢复中断", self.recover), ("确认应用当前方案", self.apply)],
        ]:
            row = self.row()
            for label, fn in controls:
                self.button(row, label, fn)
        self.output = tk.Text(w, width=98, height=21, wrap="word", state="disabled")
        self.output.pack(fill="both", expand=True, padx=10, pady=6)
        ttk.Label(w, textvariable=service.status, wraplength=720).pack(anchor="w", padx=10)
        self.show("支持按目录规则解析 BepInEx、SMAPI、环世界、2077 和 Skyrim SE 资源。\n"
                  "先选游戏目录再选 ZIP。已有管理器接管的目录请用管理器导入。\n"
                  "预览后才可写入，游戏内启用和运行效果请另行核对。")

    def row(self):
        frame = ttk.Frame(self.window)
        frame.pack(fill="x", padx=10, pady=4)
        return frame

    def button(self, row, text, action):
        def click():
            if self.service.busy:
                return
            try:
                if not self.batch and action not in (self.choose, self.research) and text != "Minecraft / Prism":
                    raise ValueError("请先选择游戏目录")
                action()
            except Exception as exc:
                messagebox.showerror("MOD 助手", str(exc), parent=self.window)
        ttk.Button(row, text=text, command=click).pack(side="left", padx=2)

    def show(self, text):
        self.output.configure(state="normal")
        self.output.delete("1.0", "end")
        self.output.insert("1.0", text)
        self.output.configure(state="disabled")

    def reset(self):
        self.batch = self.plan = None
        self.files = ()
        self.source.set("请重新选择游戏目录")
        self.show("请选择与当前游戏一致的目录。")

    def confirm(self, text):
        return messagebox.askyesno("MOD 助手", text, parent=self.window)

    def choose(self):
        path = filedialog.askdirectory(parent=self.window, mustexist=True)
        if path:
            self.reset()
            self.batch = Batch(path, self.storage, self.labels[self.choice.get()])
            label = self.batch.custom["game"] if self.batch.custom else GAMES[self.batch.game][0]
            self.source.set(f"{label}  ·  {path}")
            self.show(json.dumps(self.batch.inventory(), indent=2, ensure_ascii=False))

    def research(self):
        game = simpledialog.askstring("只读适配", "公开游戏名称", parent=self.window)
        if not game:
            return
        program = filedialog.askopenfilename(parent=self.window, title="选择游戏主程序（不运行）",
                                             filetypes=[("游戏主程序", "*.exe")])
        if not program:
            return
        sample = filedialog.askopenfilename(parent=self.window, title="选择用于试配的 ZIP",
                                            filetypes=[("本地 MOD", "*.zip")])
        if not sample:
            return
        endpoint = chat_endpoint()
        reviewer = browser_auditor(endpoint)
        key = os.environ.get("ICT_BRAVE_SEARCH_KEY")
        if not key:
            raise ValueError("需要配置 ICT_BRAVE_SEARCH_KEY")
        if not self.confirm(f"向 Brave 发送游戏名并查询安装资料，{reviewer.base} 负责审核，"
                            f"{endpoint.base} 根据公开资料选择规则。压缩包只在本机试配。"):
            return
        root = Path(program).parent
        search = AuditedSearch(lambda q: brave_search(q, key), SearchAuditAgent(reviewer.chat_text))
        def work():
            rule = adapt.propose(game, search, lambda ctx: structured(endpoint, adapt.RULES, ctx))
            rule["marker"] = Path(program).name
            adapt.validate(root, rule)
            from .mods.prism import bounded
            from .mods.layouts import LIMIT
            record = adapt.route(bounded(Path(sample), LIMIT), rule, Path(sample).stem, 2 * LIMIT)
            return rule, list(record["files"])
        def done(result):
            rule, paths = result
            self.show("仅试配，未部署。\n" + rule["source"] + "\n" + "\n".join(paths))
            if self.confirm(f"资料 {rule['source']}\n候选规则 {rule['recipe']}，匹配 {len(paths)} 项。"
                            "将规则保存在本机供此目录使用？每次安装仍需确认。"):
                adapt.remember(self.storage, root, rule)
                self.choice.set("按目录识别")
                self.batch = Batch(root, self.storage)
                self.source.set(f"{game}  ·  {root}")
                self.select([sample])
        self.run(work, done)

    def select(self, files):
        self.files = tuple(map(Path, files))
        self.plan = None
        self.show("本次文件\n" + "\n".join(p.name for p in self.files))

    def choose_files(self):
        files = filedialog.askopenfilenames(parent=self.window, filetypes=[("ZIP", "*.zip")])
        if files:
            self.select(files)

    def run(self, work, callback=None):
        current = self.batch
        self.plan = None
        self.show("正在处理，请等待…")
        def guard():
            try:
                return True, work()
            except Exception as exc:
                return False, str(exc)
        def finish(pair):
            if not self.window.winfo_exists() or current is not self.batch:
                return
            ok, value = pair
            if not ok:
                self.show("未完成。\n" + value)
            elif callback:
                try:
                    callback(value)
                except Exception as exc:
                    self.show("未完成。\n" + str(exc))
            elif isinstance(value, dict) and "revision" in value:
                self.plan = value
                self.show(describe(value))
            else:
                self.show(value if isinstance(value, str) else json.dumps(value, indent=2, ensure_ascii=False))
        self.service.submit(guard, finish)
        self.service.status.set("MOD 助手正在处理…")

    def direct(self, update=False):
        batch, files, online = self.batch, self.files, self.online.get()
        packages = split_projects(self.request.get())
        self.run(lambda: batch.install_mods(files, packages, online=online, update=update))

    def updates(self):
        if self.confirm("向 Thunderstore 查询全部启用的受管插件版本并生成方案？不自动更新框架。"):
            self.run(self.batch.update_all)

    def ai(self):
        endpoint = chat_endpoint()
        request = self.request.get()
        online = self.online.get()
        key = os.environ.get("ICT_BRAVE_SEARCH_KEY") if online else None
        search = None
        notice = f"向 {endpoint.base} 发送本轮需求、游戏名、已选包名和受管项目清单。最多六轮，只能提出预览。"
        if key:
            review = browser_auditor(endpoint)
            search = AuditedSearch(lambda q: brave_search(q, key), SearchAuditAgent(review.chat_text))
            notice += f"允许向 Brave 搜索公开项目名，结果由 {review.base} 独立审核。"
        if not self.confirm(notice):
            return
        import re
        candidates = re.findall(r"(?<![A-Za-z0-9_])[A-Za-z0-9_]+-[A-Za-z0-9_]+(?:-\d+\.\d+\.\d+)?", request)
        candidates += re.findall(r"https://thunderstore\.io/c/[\w-]+/p/\w+/\w+/(?:[\d.]+/)?", request)
        tools = Tools(self.batch, self.files, candidates, online=online, search=search)
        self.run(lambda: tools.run(request, lambda context: structured(endpoint, GUIDE, context),
                                   review=self.service.reviews.reviewer(endpoint)))

    def command(self, tool, ids=()):
        tools = Tools(self.batch)
        self.run(lambda: tools.call(dict(tool=tool, ids=ids)))

    def manage(self, action):
        keys = list(self.batch.inventory()["managed"])
        if not keys:
            raise ValueError("还没有受管项目")
        result = simpledialog.askstring("受管 MOD", "输入要操作的编号，逗号分隔\n" +
            "\n".join(f"{i+1}  {k}" for i, k in enumerate(keys)), parent=self.window)
        if result:
            picks = [int(x) for x in split_projects(result)]
            if not all(1 <= i <= len(keys) for i in picks):
                raise ValueError("无效编号")
            self.command(action, [keys[i-1] for i in picks])

    def check(self):
        batch = self.batch
        self.run(lambda: {"inventory": batch.inventory(), "check": batch.check()})

    def history(self):
        rows = self.batch.engine.history(100)
        if not rows:
            raise ValueError("暂无部署记录")
        text = "\n".join(f"{i} · {date} UTC · {s} · {p['action']} · {len(p['changes'])} 个文件"
                         for i, date, s, p in rows)
        self.service.show_text("最近 100 条记录", text, parent=self.window)
        number = simpledialog.askinteger("切换组合", "输入要恢复的历史序号，取消则只查看", parent=self.window)
        if number:
            batch = self.batch
            self.run(lambda: batch.profile(number))

    def recover(self):
        if self.confirm("确认游戏已退出？恢复上次中断任务前的文件。"):
            self.run(self.batch.engine.recover, lambda ok: self.show("恢复完成" if ok else "没有中断任务"))

    def apply(self):
        batch, plan = self.batch, self.plan
        if not plan:
            raise ValueError("请先预览")
        if any(r.get("loader") for r in plan["after"].values()) and any(
                p == "winhttp.dll" and new for p, _, new in plan["changes"]):
            if not self.confirm("此方案包含加载框架，将写入游戏根目录。确认你信任这个来源并允许安装加载器？"):
                return
        if self.confirm(f"请退出游戏及管理器，确认来源可信。第三方模组可能运行代码。\n{batch.root}\n"
                        f"按当前方案处理 {len(plan['changes'])} 个文件？"):
            self.run(lambda: batch.apply(plan["revision"]), lambda count: self.show(
                f"已处理并核验 {count} 个文件。未启动游戏。可检查文件或预览回滚。"))

    def page(self):
        value = simpledialog.askstring("打开官方页面", "粘贴 Nexus Mods 模组链接或 Steam 创意工坊链接", parent=self.window)
        if not value:
            return
        game = self.batch.game
        if os.environ.get("ICT_NEXUS_API_KEY") and "nexusmods.com" in value:
            if not self.confirm("允许向 Nexus 官方接口查询主文件列表？"):
                return
        def done(pair):
            url, files = pair
            self.show("由平台处理下载、订阅和授权。下载 ZIP 后可在此预览。\n" + url + "\n" + str(files))
            if self.confirm("用默认浏览器打开 " + url + "？"):
                webbrowser.open(url)
        self.run(lambda: external_page(value.strip(), game), done)

    def export(self):
        path = filedialog.asksaveasfilename(parent=self.window, defaultextension=".json")
        if path:
            save_profile(self.batch, Path(path))
            self.service.status.set("已导出启用的项目版本，无本地文件。")

    def load(self):
        path = filedialog.askopenfilename(parent=self.window, filetypes=[("组合", "*.json")])
        if path and self.confirm("按清单从 Thunderstore 下载文件并预览？"):
            batch = self.batch
            self.run(lambda: load_profile(batch, Path(path)))

    def manager(self):
        if not self.plan:
            raise ValueError("请先预览 Skyrim 资源安装")
        path = filedialog.asksaveasfilename(parent=self.window, defaultextension=".zip")
        if path:
            manager_archive(self.batch, self.plan, Path(path))
            self.plan = None
            self.show("已导出管理器可导入的 ZIP，请在管理器中安装。没有写入游戏目录。")
