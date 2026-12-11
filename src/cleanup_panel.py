"""Separate user activation from assistant-accessible cleanup settings."""
from pathlib import Path
import subprocess
import sys
from tkinter import messagebox, simpledialog

from .memory_cleanup_settings import CleanupSettings, read_settings


class CleanupPanel:
    def __init__(self, owner, services):
        self.owner = owner
        self.services = services
        self.root = Path(__file__).resolve().parents[1]
        self.settings = CleanupSettings(services.library.path.with_name("memory-cleanup.json"),
                                        self.root / "docs" / "memory-cleanup-settings.md")

    def guide(self):
        self.services.show_text("内存参数恢复手册", self.settings.call("read_cleanup_manual", {}))

    def edit(self):
        current = read_settings(self.settings.path)["mode"]
        request = simpledialog.askstring("内存参数", f"当前为 {current}，请输入你要改成的模式。", parent=self.owner)
        if request is None:
            return
        self.change(request)

    def local_request(self, request):
        if ("内存" in request and any(word in request for word in ("改成", "改为", "设为", "切换为"))
                and any(word in request for word in ("普通", "默认", "全量", "default", "full"))
                and not any(word in request for word in ("?", "？", "怎么", "如何"))):
            self.change(request)
            return True
        return False

    def change(self, request):
        try:
            mode = self.settings.requested_mode(request)
            label = {"full": "全量清理", "default": "普通清理"}[mode]
            if messagebox.askyesno("确认修改参数", f"将下次手动清理模式设为「{label}」？",
                                   parent=self.owner):
                self.settings.call("set_memory_cleanup_mode", {"mode": mode})
                self.services.status.set(f"已更改参数。下次由你点击时使用{label}。")
        except (ValueError, OSError) as error:
            self.services.status.set(str(error))

    def user_launch(self):
        script = self.root / "scripts" / "memory-cleanup-button.pyw"
        if not script.with_name("memreduct.exe").is_file():
            self.services.status.set("请将官方 memreduct.exe 放到 scripts 目录再点击内存整理。")
            return
        try:
            subprocess.Popen([sys.executable, str(script)])
            self.services.status.set("已请求启动内存整理。")
        except OSError as error:
            self.services.status.set(f"启动失败：{error}")
