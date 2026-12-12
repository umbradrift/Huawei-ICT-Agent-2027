"""Desktop consent and review for screenshot questions and memories."""
from concurrent.futures import ThreadPoolExecutor
from io import BytesIO
import os
from pathlib import Path
import tkinter as tk
from tkinter import filedialog, messagebox, simpledialog, ttk

from .review_panel import ReviewQueue
from .memory_workflow import read_screenshot_evidence
from .screenshot_assistant import Endpoint, ScreenshotAssistant, configured_memory


def export_capture(parent, record, status):
    extension = {"JPEG": ".jpg", "PNG": ".png", "WEBP": ".webp"}[record["encoding"]]
    path = filedialog.asksaveasfilename(parent=parent, defaultextension=extension,
                                        initialfile=record["capture_id"] + extension)
    if path:
        try:
            Path(path).write_bytes(record["image"])
            status.set("已导出原图。")
        except OSError as error:
            status.set(f"导出失败：{error}")


class ScreenshotPanel:
    def __init__(self, root, library, status):
        self.root = root
        self.library = library
        self.status = status
        self.memory_path = Path(os.environ.get("ICT_MEMORY_DB") or library.path.with_name("memory.sqlite3"))
        self.reviews = ReviewQueue()
        self.worker = ThreadPoolExecutor(max_workers=1)
        self.busy = False

    def close(self):
        self.reviews.closed.set()
        self.worker.shutdown(wait=False, cancel_futures=True)

    def start_memory(self, game_id, capture_id):
        if self.busy:
            return
        try:
            endpoint = Endpoint.configured("ICT_VISION")
            embedding = Endpoint.configured("ICT_EMBEDDING")
            source = self.library.source(game_id, capture_id)
            if source is None:
                raise ValueError("找不到选中的截图。")
        except (ValueError, OSError) as error:
            self.status.set(str(error))
            return
        note = simpledialog.askstring("截图记忆", "补充要记住的事（可留空）", parent=self.root)
        if note is None:
            return
        warning = "这张图来自整台显示器，可能包含通知或覆盖层。\n\n" if source == "display" else ""
        if not messagebox.askyesno(
            "确认发送所选截图",
            warning + f"将 {game_id} 的所选截图和输入的文字发送到 {endpoint.base}（{endpoint.model}）。",
            parent=self.root,
        ):
            return
        assistant = ScreenshotAssistant(self.library, endpoint.vision)
        def review(draft):
            def write():
                store = configured_memory(self.memory_path, embedding)
                return assistant.save(draft, store)

            self.review_memory(draft.title, draft.detail, embedding, write)

        self.submit(lambda: assistant.draft(game_id, capture_id, note), review)

    def review_memory(self, title, detail, embedding, write, *, parent=None):
        def save():
            if not self.busy:
                dialog.destroy()
                self.submit(write, lambda memory_id: self.show_text(
                    "记忆已保存", f"记忆 ID：{memory_id}", parent=parent,
                ))

        dialog = self.show_text(
            "审阅记忆",
            f"{title}\n\n{detail}\n\n"
            f"确认后会把标题和详述发送到 {embedding.base} 生成向量，并保存在本机记忆库。",
            parent=parent,
        )
        ttk.Button(dialog, text="确认写入记忆", command=save).pack(anchor="e", padx=10, pady=(0, 8))

    def show_text(self, title, text, *, parent=None):
        owner = parent or self.root
        dialog = tk.Toplevel(owner)
        dialog.title(title)
        dialog.transient(owner)
        content = tk.Text(dialog, width=65, height=17, wrap="word", padx=8, pady=8)
        content.pack(fill="both", expand=True, padx=8, pady=8)
        content.insert("1.0", text)
        content.configure(state="disabled")
        return dialog

    def evidence(self):
        from PIL import Image, ImageTk

        memory_id = simpledialog.askstring("回看记忆证据", "输入记忆 ID", parent=self.root)
        if not memory_id:
            return
        try:
            link = read_screenshot_evidence(self.memory_path, memory_id.strip())
            record = self.library.get(link.game_id, link.capture_id) if link else None
            if record is None:
                self.status.set("找不到这条记忆对应的本机截图。")
                return
            dialog = tk.Toplevel(self.root)
            dialog.title(f"{link.game_id} · 截图证据")
            with Image.open(BytesIO(record["image"])) as original:
                original.thumbnail((720, 520))
                image = ImageTk.PhotoImage(original)
            label = ttk.Label(dialog, image=image)
            label.image = image
            label.pack()
            ttk.Label(dialog, text=link.capture_id).pack(padx=8, pady=8)
            ttk.Button(dialog, text="导出原图",
                       command=lambda: export_capture(dialog, record, self.status)).pack(pady=(0, 8))
        except (OSError, ValueError) as error:
            self.status.set(f"无法打开证据：{error}")

    def submit(self, work, done):
        self.busy = True
        self.status.set("正在等待模型响应…")
        future = self.worker.submit(work)

        def finish():
            self.reviews.poll(self.root)
            if not future.done():
                self.root.after(80, finish)
                return
            self.busy = False
            try:
                result = future.result()
                self.status.set("处理完成。")
                done(result)
            except Exception as error:
                self.status.set(f"截图助手处理失败：{error}")

        self.root.after(80, finish)
