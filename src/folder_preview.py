"""Desktop preview and confirmation for a FolderDraft database."""
import argparse
from pathlib import Path, PurePosixPath
import tkinter as tk
from tkinter import messagebox, ttk

from .folder_draft import FolderDraft


def show(draft):
    window = tk.Tk()
    window.title("文件夹整理预览")
    window.geometry("850x580")
    header = ttk.Label(window, padding=12)
    header.pack(fill="x")
    content = ttk.Frame(window, padding=(12, 0))
    content.pack(fill="both", expand=True)
    tree = ttk.Treeview(content, columns=("kind",), selectmode="browse")
    tree.heading("#0", text="文件夹和文件")
    tree.heading("kind", text="类型")
    tree.column("kind", width=90, stretch=False)
    scrollbar = ttk.Scrollbar(content, orient="vertical", command=tree.yview)
    tree.configure(yscrollcommand=scrollbar.set)
    scrollbar.pack(side="right", fill="y")
    tree.pack(side="left", fill="both", expand=True)
    footer = ttk.Frame(window, padding=12)
    footer.pack(fill="x")
    current = {}

    def refresh():
        current.clear()
        current.update(draft.preview())
        tree.delete(*tree.get_children())
        for item in current["entries"]:
            path = PurePosixPath(item["path"])
            parent = path.parent.as_posix() if len(path.parts) > 1 else ""
            tree.insert(parent, "end", iid=item["path"], text=path.name,
                        values=("文件夹" if item["kind"] == "directory" else "文件",))
        editable = current["status"] == "editable"
        status = {"editable": "草稿", "applied": "已应用",
                  "applying": "应用中或上次意外中断", "interrupted": "部分操作可能已应用"}
        header.configure(text=f'{current["root"]}  ·  {status[current["status"]]}  ·  '
                              f'{current["cursor"]} 步  ·  跳过 {len(current["skipped"])} 项')
        undo.configure(state="normal" if editable and current["cursor"] else "disabled")
        redo.configure(state="normal" if editable and current["can_redo"] else "disabled")
        apply.configure(state="normal" if editable and current["cursor"] else "disabled")

    def step(direction):
        try:
            draft.step(direction)
            refresh()
        except (ValueError, OSError) as exc:
            messagebox.showerror("无法切换步骤", str(exc), parent=window)

    def confirm():
        moves = [move for batch in current["steps"] for move in batch]
        summary = "\n".join(f"{source} → {target}" for source, target in moves[:8])
        if len(moves) > 8:
            summary += f"\n另有 {len(moves) - 8} 项"
        if not messagebox.askyesno("应用到真实文件夹",
                                   f"将执行 {len(moves)} 项移动或改名。\n\n{summary}",
                                   parent=window):
            return
        try:
            result = draft.apply(current["revision"])
        except (ValueError, OSError) as exc:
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
            messagebox.showinfo("应用完成", f"已完成 {len(moves)} 项。", parent=window)

    undo = ttk.Button(footer, text="上一步", command=lambda: step(-1))
    redo = ttk.Button(footer, text="下一步", command=lambda: step(1))
    apply = ttk.Button(footer, text="确认并应用", command=confirm)
    undo.pack(side="left")
    redo.pack(side="left", padx=6)
    ttk.Button(footer, text="刷新预览", command=refresh).pack(side="left")
    apply.pack(side="right")
    refresh()
    window.mainloop()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("database", type=Path)
    parser.add_argument("--capture", type=Path, metavar="ROOT")
    args = parser.parse_args()
    show(FolderDraft.capture(args.capture, args.database) if args.capture
         else FolderDraft(args.database))
