"""User-facing confirmation and removal of recorded desktop procedures."""
import sqlite3
import tkinter as tk
from tkinter import ttk, messagebox

from .desktop_experience import history, forget
from .desktop_forms import Form
from .screenshot_assistant import Endpoint, configured_memory


def confirm_lesson(owner, services, trail, task):
    if not trail or not trail.finished or not trail.records or trail.reason or services.busy:
        return
    try:
        endpoint = Endpoint.configured("ICT_EMBEDDING")
        fields = Form(owner, "仅在你已确认本次操作成功时保存", [
            ("goal", "本次实际完成的目标（删去私密信息，最多 100 字）", task[:100], 2),
            ("note", "以后要注意什么（可空，最多 200 字）", "", 3),
        ]).result
        if fields is None:
            return
        lesson = trail.lesson(**fields)
        memory = lesson.memory()
    except ValueError as exc:
        messagebox.showwarning("暂不能保存", str(exc), parent=owner)
        return

    def save():
        store = configured_memory(services.memory_path, endpoint)
        store.save(memory, attach=lesson.attach)
        return memory.id

    services.review_memory(memory.title, memory.detail, endpoint, save, parent=owner)


def show_history(owner, services, app):
    try:
        rows = history(services.memory_path, app)
    except (OSError, sqlite3.Error) as exc:
        messagebox.showwarning("经验读取失败", str(exc), parent=owner)
        return
    if not rows:
        messagebox.showinfo("操作经验", "该程序还没有保存过操作经验。", parent=owner)
        return
    dialog = tk.Toplevel(owner)
    dialog.title("本机操作经验 · " + app.name)
    ttk.Label(dialog, text="包含历史版本。助手只参考与当前版本和起始界面匹配的经验。", padding=8).pack()
    box = tk.Listbox(dialog, width=88, height=12, exportselection=False)
    scroll = ttk.Scrollbar(dialog, command=box.yview)
    scroll.pack(side="right", fill="y")
    box.configure(yscrollcommand=scroll.set)
    for _, title, _ in rows:
        box.insert("end", title)
    box.pack(fill="both", expand=True, padx=10)
    box.selection_set(0)

    def inspect():
        if box.curselection():
            _, title, detail = rows[box.curselection()[0]]
            services.show_text(title, detail, parent=dialog)

    def remove():
        if not box.curselection() or services.busy:
            return
        index = box.curselection()[0]
        memory_id, title, _ = rows[index]
        if not messagebox.askyesno("删除经验", f"从本机统一记忆库删除这条记忆及关联路径？此操作无法撤销。\n\n{title}",
                                   parent=dialog, default="no"):
            return
        try:
            forget(services.memory_path, app, memory_id)
        except (OSError, ValueError, sqlite3.Error) as exc:
            messagebox.showwarning("未能删除", str(exc), parent=dialog)
            return
        rows.pop(index)
        box.delete(index)
        if not rows:
            dialog.destroy()
        else:
            box.selection_set(min(index, len(rows)-1))

    box.bind("<Double-1>", lambda _: inspect())
    line = ttk.Frame(dialog, padding=10)
    line.pack(fill="x")
    ttk.Button(line, text="查看步骤", command=inspect).pack(side="left")
    ttk.Button(line, text="删除所选经验", command=remove).pack(side="right")
