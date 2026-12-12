"""Desktop preview and confirmation for a FolderDraft database."""
import argparse
import sqlite3
from pathlib import Path
import tkinter as tk
from tkinter import messagebox, ttk

from .folder_draft import FolderDraft
from .folder_views import FolderViews, desktop_geometry


def show(draft, *, parent=None, on_complete=None):
    window = tk.Toplevel(parent) if parent is not None else tk.Tk()
    window.title("文件夹整理预览")
    window.geometry("850x580")
    header = ttk.Label(window, padding=12)
    header.pack(fill="x")
    content = ttk.Frame(window, padding=(12, 0))
    content.pack(fill="both", expand=True)
    desktop = desktop_geometry()
    root = Path(draft.preview()["root"]).resolve()
    views = FolderViews(content, desktop if desktop and desktop[0] == root else None)
    footer = ttk.Frame(window, padding=12)
    footer.pack(fill="x")
    current = {}

    def refresh():
        current.clear()
        current.update(draft.preview())
        views.update(current)
        editable = current["status"] == "editable"
        status = {"rolled_back": "已撤销", "reverting": "撤销中或已中断", "editable": "草稿", "applied": "已应用",
                  "applying": "应用中或上次意外中断", "interrupted": "部分操作可能已应用"}
        header.configure(text=f'{current["root"]}  ·  {status[current["status"]]}  ·  '
                              f'{current["cursor"]} 步  ·  跳过 {len(current["skipped"])} 项')
        undo.configure(state="normal" if editable and current["cursor"] else "disabled")
        redo.configure(state="normal" if editable and current["can_redo"] else "disabled")
        rollback.configure(state="normal" if current["recoverable"] else "disabled")
        apply.configure(state="normal" if editable and current["cursor"] else "disabled")

    def step(direction):
        try:
            draft.step(direction)
            refresh()
        except (ValueError, OSError, sqlite3.Error) as exc:
            messagebox.showerror("无法切换步骤", str(exc), parent=window)

    def confirm(reverse=False):
        moves = [move for batch in current["steps"] for move in batch]
        if reverse:
            moves = [(b, a) for a, b in reversed(moves)]
        summary = "\n".join(f"{source} → {target}" for source, target in moves[:8])
        if len(moves) > 8:
            summary += f"\n另有 {len(moves) - 8} 项"
        title = "撤销已应用的整理" if reverse else "应用到真实文件夹"
        note = ("将按记录反向移动，遇到冲突停止。中断时会先核对最近一步。" if reverse
                else "将移动或改名并按需创建目标目录。")
        if not messagebox.askyesno(title, f"{note}\n记录共 {len(moves)} 项。\n\n{summary}",
                                   default="no", parent=window):
            return
        try:
            result = (draft.rollback if reverse else draft.apply)(current["revision"])
        except (ValueError, OSError, sqlite3.Error) as exc:
            refresh()
            messagebox.showerror("未能应用", str(exc), parent=window)
            return
        refresh()
        if result["failure"]:
            error = result["failure"]
            messagebox.showerror("操作中断",
                                 f'已完成 {len(result["completed"])} 项。\n'
                                 f'{error["source"]} → {error["target"]}\n{error["error"]}',
                                 parent=window)
        else:
            note = f"已完成 {len(result['completed'])} 项。"
            if result["retained"]:
                note += "\n以下目录已变化或非空，已保留。\n" + "\n".join(result["retained"][:10])
            messagebox.showinfo("撤销完成" if reverse else "应用完成", note, parent=window)
            if on_complete and result["completed"]:
                on_complete(window, root, result["completed"], reverse)

    undo = ttk.Button(footer, text="上一步", command=lambda: step(-1))
    redo = ttk.Button(footer, text="下一步", command=lambda: step(1))
    apply = ttk.Button(footer, text="确认并应用", command=confirm)
    undo.pack(side="left")
    redo.pack(side="left", padx=6)
    ttk.Button(footer, text="刷新预览", command=refresh).pack(side="left")
    rollback = ttk.Button(footer, text="撤销实际整理", command=lambda: confirm(True))
    apply.pack(side="right")
    rollback.pack(side="right", padx=8)
    refresh()
    window.update_idletasks()
    views.fit_tree()
    if parent is None:
        window.mainloop()
    return window


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("database", type=Path)
    parser.add_argument("--capture", type=Path, metavar="ROOT")
    args = parser.parse_args()
    show(FolderDraft.capture(args.capture, args.database) if args.capture
         else FolderDraft(args.database))
