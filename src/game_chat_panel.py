"""Tk main chat panel. Model requests are approved by the desktop user."""
import os
import tkinter as tk
from tkinter import messagebox, ttk

from .screenshot_assistant import OVERRIDES
from .browser_panel import browser_auditor
from .game_conversation import GameConversation, endpoint_model
from .game_online import GameSourceCatalog
from .game_online_service import configured_online
from .screenshot_assistant import Endpoint, configured_memory


class GameChatPanel:
    def __init__(self, owner, catalog, manuals, screenshots, select_game, tools,
                 research, suggest_game, local_request):
        self.owner = owner
        self.catalog = catalog
        self.manuals = manuals
        self.source_catalog = GameSourceCatalog(manuals.bundled / "source-handbook.md")
        self.screenshots = screenshots
        self.select_game = select_game
        self.tools = tools
        self.research = research
        self.suggest_game = suggest_game
        self.local_request = local_request
        self.window = None
        self.game = None
        self.group = "未分类"
        self.evidence = None
        self.history = {}
        self.labels = {"未识别游戏": None, **{f"{game.name} · {game.game_id}": game
                                            for game in catalog.games.values()}}

    def open(self, game, group, evidence=None):
        if self.window is None:
            self._create()
        self.update_game(game, group)
        if evidence is not None:
            self.evidence = evidence
            self._update_attachment()
        self.window.deiconify()
        self.window.lift()
        self.input.focus_set()

    def _create(self):
        self.window = tk.Toplevel(self.owner)
        self.window.title("游戏助手")
        self.window.minsize(585, 420)
        self.window.protocol("WM_DELETE_WINDOW", self.window.withdraw)
        body = ttk.Frame(self.window, padding=12)
        body.pack(fill="both", expand=True)
        header = ttk.Frame(body)
        header.pack(fill="x")
        ttk.Label(header, text="当前游戏").pack(side="left")
        self.game_picker = ttk.Combobox(header, values=list(self.labels), state="readonly", width=30)
        self.game_picker.pack(side="left", padx=8)
        self.game_picker.bind("<<ComboboxSelected>>", self._pick_game)
        self.tools(header).pack(side="right")
        self.transcript = tk.Text(body, state="disabled", wrap="word", width=65, height=19)
        self.transcript.pack(fill="both", expand=True, pady=8)
        attachments = ttk.Frame(body)
        attachments.pack(fill="x")
        self.attachment_label = ttk.Label(attachments)
        self.attachment_label.pack(side="left")
        ttk.Button(attachments, text="移除附件", command=self._remove_attachment).pack(side="right")
        self.input = ttk.Entry(body)
        self.input.pack(fill="x", pady=6)
        self.input.bind("<Return>", lambda _: self.send())
        controls = ttk.Frame(body)
        controls.pack(fill="x")
        self.use_memory = tk.BooleanVar(value=False)
        self.use_online = tk.BooleanVar(value=True)
        ttk.Checkbutton(controls, text="本轮使用长期记忆", variable=self.use_memory).pack(side="left")
        ttk.Checkbutton(controls, text="允许按需查公开资料", variable=self.use_online).pack(side="left", padx=8)
        ttk.Button(controls, text="发送", command=self.send).pack(side="right")
        self.status = ttk.Label(body, textvariable=self.screenshots.status, wraplength=545)
        self.status.pack(anchor="w", pady=(5, 0))

    def add_game(self, game):
        self.labels[f"{game.name} · {game.game_id}"] = game
        if self.window is not None:
            self.game_picker.configure(values=list(self.labels))

    def update_game(self, game, group):
        if (game, group) != (self.game, self.group):
            self.evidence = None
        self.game, self.group = game, group
        if self.window is not None:
            label = next(label for label, identity in self.labels.items() if identity == game)
            self.game_picker.set(label)
            self._update_attachment()
            self._render()

    def _pick_game(self, _event):
        self.select_game(self.labels[self.game_picker.get()])
        self.update_game(self.game, self.group)

    def _remove_attachment(self):
        self.evidence = None
        self._update_attachment()

    def _update_attachment(self):
        label = f"本轮附图  {self.evidence.capture_id[:12]}" if self.evidence else "本轮无截图附件"
        self.attachment_label.configure(text=label)

    def _render(self):
        self.transcript.configure(state="normal")
        self.transcript.delete("1.0", "end")
        for user, reply in self.history.get(self.group, []):
            self.transcript.insert("end", f"你  {user}\n\n助手  {reply.answer}\n")
            if reply.sources:
                self.transcript.insert("end", "本轮读取  " + "、".join(reply.sources) + "\n")
            self.transcript.insert("end", "\n")
        self.transcript.configure(state="disabled")
        self.transcript.see("end")

    def send(self):
        if self.screenshots.busy:
            self.screenshots.status.set("请等待上一项模型请求结束。")
            return
        question = self.input.get().strip()
        if not question or len(question) > 4000:
            self.screenshots.status.set("请输入 1 至 4000 字的问题。")
            return
        if self.local_request(question):
            self.input.delete(0, "end")
            return
        game, group, evidence = self.game, self.group, self.evidence
        try:
            scope = "ICT_VISION" if evidence or not ("ICT_CHAT" in OVERRIDES or os.environ.get("ICT_CHAT_BASE_URL")) else "ICT_CHAT"
            endpoint = Endpoint.configured(scope)
            embedding = Endpoint.configured("ICT_EMBEDDING") if self.use_memory.get() else None
            review = None
            if self.use_online.get() and game and self.source_catalog.entries(game.game_id, self.manuals):
                try:
                    review = browser_auditor(endpoint)
                except ValueError:
                    pass
            online = configured_online(
                self.source_catalog, self.manuals, endpoint, review,
                action_review=self.screenshots.reviews.reviewer(endpoint),
            ) if review else None
            assistant = GameConversation(self.catalog, self.manuals, self.screenshots.library,
                                         endpoint_model(endpoint), sources=self.source_catalog, online=online)
            source = assistant.attachment_source(game, group, evidence)
        except (ValueError, OSError) as error:
            self.screenshots.status.set(str(error))
            return
        history = tuple(message for text, reply in self.history.get(group, [])[-6:]
                        for message in ({"role": "user", "content": text},
                                        {"role": "assistant", "content": reply.answer}))
        notice = f"向 {endpoint.base}（{endpoint.model}）发送本轮问题、近期对话和按需读取的手册内容。"
        if evidence:
            notice += "\n本轮包含所选截图。"
        if source == "display":
            notice += "整屏截图可能含通知或其他覆盖层。"
        if embedding:
            notice += f"\n向 {embedding.base} 发送文本检索词，允许模型读取本轮相关个人记忆。"
        if online:
            notice += ("\n如需查最新公开信息，可查询该游戏的推荐站点，审核通过的资讯摘要可加入本机手册。"
                       f"网页资料审核端点为 {review.base}。如需计算，只传本轮明文写出的公开构筑字段。")
        if not messagebox.askyesno("确认发送本轮对话", notice, parent=self.window):
            return
        self.research(game)

        def run():
            store = configured_memory(self.screenshots.memory_path, embedding) if embedding else None
            return assistant.answer(game, group, question, history, store=store, evidence=evidence)

        def finished(reply):
            self.history.setdefault(group, []).append((question, reply))
            if self.group == group:
                self._render()
                if reply.suggested_game:
                    self.suggest_game(reply.suggested_game)
            if reply.memory is not None:
                def save():
                    store = configured_memory(self.screenshots.memory_path, embedding)
                    store.save(reply.memory, screenshot=reply.evidence)
                    return reply.memory.id

                self.screenshots.review_memory(reply.memory.title, reply.memory.detail, embedding, save,
                                               parent=self.window)

        self.input.delete(0, "end")
        self._remove_attachment()
        self.screenshots.submit(run, finished)
