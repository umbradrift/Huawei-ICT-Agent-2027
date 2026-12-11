"""Opt-in registration and status for independently researched local guides."""
from pathlib import Path
from tkinter import messagebox
from uuid import uuid4

from .desktop_forms import Form
from .game_research_service import LocalGameRegistry, configured_worker


class ResearchPanel:
    def __init__(self, owner, catalog, manuals, services):
        self.owner = owner
        self.manuals = manuals
        self.services = services
        self.registry = LocalGameRegistry(services.library.path.with_name("game-registry.sqlite3"), catalog,
                                          [item.stem for item in (manuals.bundled / "genres").glob("*.md")])
        self.worker = None
        self.tried = set()

    def register(self, selected, name=""):
        data = Form(self.owner, "登记游戏", [
            ("name", "公开游戏名，勿填写个人信息", name, 1),
            ("genre", "类型 ID：" + "、".join(sorted(self.registry.genres)), "action-rpg", 1),
            ("version", "游戏版本（可选）", "", 1),
            ("region", "公开区服名称（可选）", "", 1),
        ]).result
        if data:
            try:
                game = self.registry.add("local-" + uuid4().hex[:12], data["name"], data["genre"],
                                         data["version"] or None, data["region"] or None)
                selected(game)
            except (OSError, ValueError) as error:
                self.services.status.set(str(error))

    def ask_missing(self, game, *, retry=False):
        if not game or self.manuals.has_manual(game.game_id):
            return
        request = self.registry.request(game)
        if not request or (game.game_id in self.tried and not retry):
            return
        try:
            if self.worker is None:
                self.worker = configured_worker(self.manuals)
        except ValueError as error:
            if retry:
                self.services.status.set(str(error))
            return
        if not messagebox.askyesno("研究缺少的游戏手册",
            f"允许以「{request.game_name}」及已填的公开版本、区服搜索并创建本机手册？",
            parent=self.owner):
            self.tried.add(game.game_id)
            return
        self.tried.add(game.game_id)
        future = self.worker.submit(request)
        self.services.status.set("正在后台研究，当前对话可先使用类型手册。")

        def finish():
            if not future.done():
                self.owner.after(250, finish)
                return
            try:
                result = future.result()
                self.services.status.set(f"手册已创建：{Path(result).name}。下一轮会自动读取。")
            except (ValueError, OSError, RuntimeError):
                self.services.status.set("建册未完成，仍可使用类型手册。可从游戏工具重试。")
            except Exception:
                self.services.status.set("研究或审核服务暂不可用，仍可使用类型手册。")

        self.owner.after(250, finish)

    def close(self):
        if self.worker:
            self.worker.close(wait=False)
