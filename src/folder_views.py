"""Read-only views of one folder-draft revision."""
import ctypes
from math import ceil, sqrt
import os
from pathlib import Path, PurePosixPath
import tkinter as tk
from tkinter import ttk
from uuid import UUID


def draft_paths(root, relative, steps):
    """Return the preview destination and the current, pre-application path."""
    original = relative
    for batch in reversed(steps):
        for source, target in reversed(batch):
            if original == target:
                original = source
    return str(Path(root) / relative), str(Path(root) / original)


def child_index(entries):
    children = {"": []}
    for item in entries:
        path = PurePosixPath(item["path"])
        parent = "" if path.parent == PurePosixPath(".") else str(path.parent)
        children.setdefault(parent, []).append(item)
        if item["kind"] == "directory":
            children.setdefault(item["path"], [])
    for siblings in children.values():
        siblings.sort(key=lambda item: (item["kind"] != "directory", item["path"].casefold()))
    return children


def tree_layout(children):
    """Place sibling branches in separate rows, centering each directory beside its children."""
    coords = {}
    pending = [("", 0, False)]
    leaf = 0
    while pending:
        path, depth, visited = pending.pop()
        descendants = children.get(path, [])
        if descendants and not visited:
            pending.append((path, depth, True))
            pending.extend((item["path"], depth + 1, False) for item in reversed(descendants))
            continue
        if descendants:
            y = (coords[descendants[0]["path"]][1] + coords[descendants[-1]["path"]][1]) / 2
        else:
            y = 24 + leaf * 34
            leaf += 1
        coords[path] = (24 + 200 * depth, y)
    return coords


def desktop_geometry():
    """Return the current user's desktop folder, primary display size and wallpaper."""
    if os.name != "nt":
        return None
    from ctypes import wintypes

    folder_guid = (ctypes.c_ubyte * 16).from_buffer_copy(
        UUID("B4BFCC3A-DB2C-424C-B029-7FE99A87C641").bytes_le
    )
    target = wintypes.LPWSTR()
    shell = ctypes.OleDLL("shell32")
    ole = ctypes.OleDLL("ole32")
    shell.SHGetKnownFolderPath.argtypes = [ctypes.c_void_p, wintypes.DWORD,
                                           wintypes.HANDLE, ctypes.POINTER(wintypes.LPWSTR)]
    ole.CoTaskMemFree.argtypes = [ctypes.c_void_p]
    try:
        shell.SHGetKnownFolderPath(ctypes.byref(folder_guid), 0, None, ctypes.byref(target))
        desktop = Path(target.value).resolve()
    except OSError:
        return None
    finally:
        ole.CoTaskMemFree(ctypes.cast(target, ctypes.c_void_p))

    user = ctypes.WinDLL("user32")
    user.GetSystemMetrics.argtypes = [ctypes.c_int]
    width, height = user.GetSystemMetrics(0), user.GetSystemMetrics(1)
    wallpaper = ctypes.create_unicode_buffer(32768)
    user.SystemParametersInfoW.argtypes = [wintypes.UINT, wintypes.UINT, ctypes.c_void_p, wintypes.UINT]
    available = user.SystemParametersInfoW(0x0073, len(wallpaper), wallpaper, 0)
    if width <= 0 or height <= 0:
        return None
    return desktop, (width, height), wallpaper.value if available else ""


def fit_rectangle(width, height, aspect):
    """Fit an aspect ratio inside the available rectangle."""
    usable_width = max(1, width)
    usable_height = max(1, height)
    fitted_width = min(usable_width, usable_height * aspect)
    return max(1, int(fitted_width)), max(1, int(fitted_width / aspect))


class PathHover:
    def __init__(self, widget, item_at, describe):
        self.widget, self.item_at, self.describe = widget, item_at, describe
        self.pending = self.popup = self.key = None
        widget.bind("<Motion>", self.motion, add=True)
        widget.bind("<Leave>", lambda _: self.clear(), add=True)

    def clear(self):
        if self.pending is not None:
            self.widget.after_cancel(self.pending)
            self.pending = None
        if self.popup is not None:
            self.popup.destroy()
            self.popup = None
        self.key = None

    def motion(self, event):
        key = self.item_at(event)
        if key == self.key:
            return
        self.clear()
        if key:
            self.key = key
            self.pending = self.widget.after(450, self.show, event.x_root, event.y_root)

    def show(self, x, y):
        self.pending = None
        self.popup = tk.Toplevel(self.widget)
        self.popup.overrideredirect(True)
        ttk.Label(self.popup, text=self.describe(self.key), padding=(8, 5),
                  relief="solid", wraplength=540).pack()
        self.popup.update_idletasks()
        x = min(x + 16, self.widget.winfo_screenwidth() - self.popup.winfo_reqwidth() - 8)
        y = min(y + 22, self.widget.winfo_screenheight() - self.popup.winfo_reqheight() - 8)
        self.popup.geometry(f"+{max(0, x)}+{max(0, y)}")


class FolderViews:
    def __init__(self, parent, desktop=None):
        self.tabs = ttk.Notebook(parent)
        self.tabs.pack(fill="both", expand=True)
        self.data = {}
        self.children = {"": []}
        self.directory = ""
        self.back_stack = []
        self.zoom = 1.0
        self.desktop = desktop
        self.wallpaper = None

        diagram = ttk.Frame(self.tabs)
        self.tabs.add(diagram, text="全树视图")
        bar = ttk.Frame(diagram, padding=(6, 4))
        bar.pack(fill="x")
        for label, command in (("适应整棵树", self.fit_tree),
                               ("缩小", lambda: self.scale_tree(1 / 1.3)),
                               ("放大", lambda: self.scale_tree(1.3))):
            ttk.Button(bar, text=label, command=command).pack(side="left", padx=(0, 4))
        self.scale_label = ttk.Label(bar)
        self.scale_label.pack(side="left", padx=6)
        area = ttk.Frame(diagram)
        area.pack(fill="both", expand=True)
        self.canvas = tk.Canvas(area, bg="#f1f5fa", highlightthickness=0)
        area.columnconfigure(0, weight=1)
        area.rowconfigure(0, weight=1)
        self.canvas.grid(row=0, column=0, sticky="nsew")
        for orient, row, column, axis in (("horizontal", 1, 0, "x"), ("vertical", 0, 1, "y")):
            scrollbar = ttk.Scrollbar(area, orient=orient, command=getattr(self.canvas, axis + "view"))
            scrollbar.grid(row=row, column=column, sticky="ew" if axis == "x" else "ns")
            self.canvas.configure(**{axis + "scrollcommand": scrollbar.set})
        self.canvas.bind("<MouseWheel>", self.tree_wheel)
        self.canvas.bind("<Button-4>", self.tree_wheel)
        self.canvas.bind("<Button-5>", self.tree_wheel)
        self.canvas.bind("<ButtonPress-2>", lambda e: self.canvas.scan_mark(e.x, e.y))
        self.canvas.bind("<B2-Motion>", lambda e: self.canvas.scan_dragto(e.x, e.y, gain=1))
        self.tree_hover = PathHover(self.canvas, lambda _: self.canvas_path(self.canvas), self.describe)

        self.explorer = ttk.Frame(self.tabs, padding=6)
        self.tabs.add(self.explorer, text="文件浏览")
        tools = ttk.Frame(self.explorer)
        tools.pack(fill="x", pady=(0, 6))
        self.back_button = ttk.Button(tools, text="后退", command=self.back)
        self.back_button.pack(side="left")
        self.up_button = ttk.Button(tools, text="向上一级", command=self.up)
        self.up_button.pack(side="left", padx=4)
        self.location = ttk.Label(tools)
        self.location.pack(side="left", padx=6, fill="x", expand=True)
        self.files = ttk.Treeview(self.explorer, columns=("kind",), selectmode="browse")
        self.files.heading("#0", text="名称")
        self.files.heading("kind", text="类型")
        self.files.column("kind", width=110, stretch=False)
        scroll = ttk.Scrollbar(self.explorer, orient="vertical", command=self.files.yview)
        self.files.configure(yscrollcommand=scroll.set)
        scroll.pack(side="right", fill="y")
        self.files.pack(fill="both", expand=True)
        self.files.bind("<Double-1>", lambda e: self.enter(self.files.identify_row(e.y)))
        self.files.bind("<Return>", lambda _: self.enter(self.files.focus()))
        self.files_hover = PathHover(self.files, lambda e: self.files.identify_row(e.y), self.describe)

        if desktop is not None:
            surface = ttk.Frame(self.tabs)
            self.tabs.add(surface, text="桌面模拟")
            self.desktop_info = ttk.Label(surface, padding=(8, 5))
            self.desktop_info.pack(fill="x")
            self.screen = tk.Canvas(surface, bg="#141d2a", highlightthickness=0)
            self.screen.pack(fill="both", expand=True)
            self.screen.bind("<Configure>", lambda _: self.draw_desktop())
            self.screen.bind("<Double-1>", lambda _: self.enter(self.canvas_path(self.screen)))
            self.desktop_hover = PathHover(self.screen, lambda _: self.canvas_path(self.screen), self.describe)
            if desktop[2]:
                try:
                    from PIL import Image
                    with Image.open(desktop[2]) as image:
                        self.wallpaper = image.convert("RGB")
                except (ImportError, OSError, ValueError):
                    pass

    @staticmethod
    def canvas_path(canvas):
        selected = canvas.find_withtag("current")
        return next((tag[5:] for tag in canvas.gettags(selected[0])
                     if tag.startswith("file:")), "") if selected else ""

    def describe(self, relative):
        steps = [] if self.data["status"] == "applied" else self.data["steps"]
        target, source = draft_paths(self.data["root"], relative, steps)
        return f"预览路径  {target}\n扫描时路径  {source}" if target != source else target

    def update(self, data):
        self.data = data
        self.children = child_index(data["entries"])
        self.coords = tree_layout(self.children)
        self.directory = self.directory if self.directory in self.children else ""
        self.back_stack = [path for path in self.back_stack if path in self.children]
        self.tree_hover.clear()
        self.draw_tree()
        self.draw_explorer()
        if self.desktop is not None:
            self.draw_desktop()

    def fit_zoom(self):
        max_x = max(x for x, _ in self.coords.values())
        max_y = max(y for _, y in self.coords.values())
        return min(1.0, max(1, self.canvas.winfo_width() - 18) / (max_x + 188),
                   max(1, self.canvas.winfo_height() - 18) / (max_y + 24))

    def fit_tree(self):
        self.zoom = self.fit_zoom()
        self.draw_tree()
        self.canvas.xview_moveto(0)
        self.canvas.yview_moveto(0)

    def scale_tree(self, factor):
        self.zoom = min(3.0, max(self.fit_zoom(), self.zoom * factor))
        self.draw_tree()

    def tree_wheel(self, event):
        self.scale_tree(1.2 if event.num == 4 or event.delta > 0 else 1 / 1.2)
        return "break"

    def draw_tree(self):
        c, z = self.canvas, self.zoom
        c.delete("all")
        for parent, items in self.children.items():
            px, py = self.coords[parent]
            for item in items:
                x, y = self.coords[item["path"]]
                c.create_line((px + 158) * z, py * z, (px + 178) * z, py * z,
                              (px + 178) * z, y * z, x * z, y * z, fill="#8099af")
        for path, (x, y) in self.coords.items():
            tags = (f"file:{path}",) if path else ()
            c.create_rectangle(x*z, (y-12)*z, (x+158)*z, (y+12)*z,
                               fill="#cbe2f8" if path in self.children else "#ffffff",
                               outline="#6685a1", tags=tags)
            if z >= 0.38:
                name = PurePosixPath(path).name if path else Path(self.data["root"]).name or "根目录"
                c.create_text((x+7)*z, y*z, anchor="w", text=name[:18] + ("…" if len(name)>18 else ""),
                              font=("Segoe UI", -max(6, round(12*z))), fill="#193348", tags=tags)
        c.configure(scrollregion=c.bbox("all"))
        self.scale_label.configure(text=f"{z:.1%}")

    def enter(self, path):
        if path and path in self.children:
            self.back_stack.append(self.directory)
            self.directory = path
            self.draw_explorer()
            self.tabs.select(self.explorer)

    def back(self):
        if self.back_stack:
            self.directory = self.back_stack.pop()
            self.draw_explorer()

    def up(self):
        if self.directory:
            parent = PurePosixPath(self.directory).parent.as_posix()
            self.back_stack.append(self.directory)
            self.directory = "" if parent == "." else parent
            self.draw_explorer()

    def draw_explorer(self):
        self.files_hover.clear()
        self.files.delete(*self.files.get_children())
        for item in self.children[self.directory]:
            path = item["path"]
            self.files.insert("", "end", iid=path, text=PurePosixPath(path).name,
                              values=(self.kind(path, item["kind"]),))
        self.location.configure(text=str(Path(self.data["root"]) / self.directory))
        self.up_button.configure(state="normal" if self.directory else "disabled")
        self.back_button.configure(state="normal" if self.back_stack else "disabled")

    @staticmethod
    def kind(path, kind):
        if kind == "directory":
            return "文件夹"
        return "快捷方式" if PurePosixPath(path).suffix.lower() in (".lnk", ".url") else "文件"

    def draw_desktop(self):
        if not self.data:
            return
        self.desktop_hover.clear()
        c = self.screen
        c.delete("all")
        dw, dh = self.desktop[1]
        w, h = fit_rectangle(c.winfo_width() - 16, c.winfo_height() - 16, dw / dh)
        x, y = (c.winfo_width() - w) // 2, (c.winfo_height() - h) // 2
        c.create_rectangle(x, y, x+w, y+h, fill="#263e55", outline="")
        if self.wallpaper is not None:
            from PIL import ImageOps, ImageTk
            self.background = ImageTk.PhotoImage(ImageOps.fit(self.wallpaper, (w, h)))
            c.create_image(x, y, image=self.background, anchor="nw")
        self.desktop_info.configure(
            text=f"主屏 {dw} × {dh}　{'当前壁纸' if self.wallpaper is not None else '壁纸不可用，使用纯色'}　"
                 "双击文件夹浏览 · 悬停看路径"
        )
        items = self.children[""]
        rows = max(1, ceil(sqrt(len(items) * h / w)))
        cols = max(1, ceil(len(items) / rows))
        cell_w, cell_h = min(104, w / cols), min(94, h / rows)
        for i, item in enumerate(items):
            path, kind = item["path"], item["kind"]
            label = PurePosixPath(path).name
            cx = x + (i // rows + 0.5) * cell_w
            cy = y + (i % rows + 0.5) * cell_h
            tags = (f"file:{path}",)
            size = min(28, cell_w * 0.56, cell_h * 0.46)
            c.create_rectangle(cx-size/2, cy-size*.75, cx+size/2, cy+size*.15,
                               fill="#ffd376" if kind == "directory" else "#dce8f6",
                               outline="#50657a", tags=tags)
            if self.kind(path, kind) == "快捷方式" and size >= 14:
                c.create_text(cx, cy-size*.32, text="↗", fill="#294f72",
                              font=("Segoe UI", -max(7, round(size*.53))), tags=tags)
            c.create_text(cx, cy+size*.42, text=label[:15]+("…" if len(label)>15 else ""),
                          width=max(1, cell_w-4), fill="#ffffff", font=("Segoe UI", -10), tags=tags)
