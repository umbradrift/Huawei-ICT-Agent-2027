"""Volatile, scoped samples. No title, clipboard payload or file content is sent to tasks."""
from collections import Counter
from dataclasses import dataclass, field
import os
import re
import stat
from datetime import datetime

from ..desktop_operator import BLOCKED, PRIVATE
from ..disk_space import root_path
from ..file_agent import _checked_path


EXCLUDE = re.compile(r"凭据|登录|银行|付款|认证|隐私|无痕|密码|private|incognito|sign.in|login|token|secret|credential|keepass|bitwarden|1password|\.pem$|\.key$|\.pfx$",re.I)
MODES = {"开发": ("code","pycharm64","devenv","idea64","studio64"),
         "写作": ("winword","wps","notepad","powerpnt","wpp"),
         "表格": ("excel","et"), "会议": ("teams","ms-teams","zoom","wemeetapp"),
         "阅读": ("acrord32","sumatrapdf","zotero"), "游戏": ("cs2","javaw","valorant")}


def visible(name, exclusions):
    return (name.isprintable() and not name.startswith((".","~"))
            and not PRIVATE.search(name) and not EXCLUDE.search(name)
            and not any(word.casefold() in name.casefold() for word in exclusions if word))


def directory(root, exclusions):
    path = root_path(root)
    found = {}
    with os.scandir(path) as entries:
        for n,entry in enumerate(entries):
            if n >= 1000:
                raise ValueError("目录超过 1000 项。请改选较小的目录。")
            if not visible(entry.name, exclusions):
                continue
            try:
                info = _checked_path(path,path/entry.name)
            except (PermissionError,FileNotFoundError):
                continue
            if stat.S_ISREG(info.st_mode):
                found[entry.name] = (info.st_size,info.st_mtime_ns,info.st_dev,info.st_ino,info.st_ctime_ns)
    return found


def desktop(allowed, exclusions):
    import ctypes as ct
    from ctypes import wintypes as wt
    from ..assistant.machine import windows
    from ..windows_game_capture import Windows
    api = Windows()
    api.user.GetWindowRect.argtypes = (wt.HWND,ct.POINTER(wt.RECT))
    rows = []
    for win,title in windows(allowed):
        exe = win.executable.casefold()
        if exe not in allowed or exe in BLOCKED or not visible(exe+" "+title,exclusions):
            continue
        box = wt.RECT()
        if api.user.GetWindowRect(win.hwnd,ct.byref(box)) and not api.user.IsIconic(win.hwnd):
            rows.append((exe,win.hwnd==api.foreground(),
                         (box.left,box.top,box.right-box.left,box.bottom-box.top)))
    return rows[:50]


def formats(available):
    return "、".join(label for number,label in [(15,"文件"),(13,"文本"),(8,"位图"),(2,"图片")]
                     if available(number)) or "其他或空"


@dataclass
class Observation:
    paused: bool = True
    previous: dict | None = None
    modes: Counter = field(default_factory=Counter)
    scope: tuple = ()

    def clear(self):
        self.paused = True
        self.previous = None
        self.modes.clear()
        self.scope = ()

    def sample(self, apps, folder, exclude, projects, *, scan=directory, inspect=desktop):
        if self.paused:
            raise ValueError("采样已暂停。")
        apps = frozenset(x.strip().casefold() for x in apps if x.strip())
        if not (apps or folder):
            raise ValueError("请指定应用白名单或一个目录。")
        if any(not re.fullmatch(r"[\w .+-]+\.exe",x) or x in BLOCKED or not visible(x,()) for x in apps):
            raise ValueError("只允许明确的应用文件名，如 code.exe。")
        scope = apps, folder, tuple(exclude)
        if self.scope != scope:
            self.previous = None
            self.modes.clear()
            self.scope = scope
        files = scan(folder,exclude) if folder else {}
        rows = inspect(apps,exclude) if apps else []
        front = next((exe[:-4] for exe,active,_ in rows if active),"")
        mode = next((k for k,v in MODES.items() if front in v),"其他" if front else "未知")
        self.modes[mode] += 1
        lines = ["采样时间 "+datetime.now().astimezone().isoformat(timespec="seconds")+" · 仅当前选定范围的快照",
                 "前台推断 · "+mode+"    本次会话采样次数 "+str(sum(self.modes.values())),
                 " / ".join(f"{k} {n}" for k,n in self.modes.most_common())]
        lines.extend(f"{'●' if active else '○'} {exe}   x y 宽 高 {box}" for exe,active,box in rows)
        if folder:
            old = self.previous
            if old is None:
                lines.append(f"建立目录基线 · {len(files)} 个文件")
            else:
                added,removed = files.keys()-old.keys(),old.keys()-files.keys()
                before = {old[k][2:4]:k for k in removed if len(old[k])>=4 and old[k][3]}
                moves = [before[files[k][2:4]]+" → "+k for k in sorted(added)
                         if len(files[k])>=4 and files[k][2:4] in before]
                if moves:
                    lines.append("疑似重命名（含在增减内） "+"、".join(moves[:12]))
                for name,keys in (("新增",files.keys()-old.keys()),("移出",old.keys()-files.keys()),
                                  ("变化",{k for k in files.keys() & old.keys() if files[k]!=old[k]})):
                    lines.append(f"{name} {len(keys)}   "+"、".join(sorted(keys)[:12]))
            self.previous = files
            from .projects import rank
            hits = rank(projects," ".join(files))
            names = [projects[i][0] for _,i in hits if visible(projects[i][0],exclude)]
            if names:
                lines.append("可能的项目 · "+"、".join(names[:3]))
        return "\n".join(lines)


def open_observer(dash):
    from tkinter import Toplevel, StringVar, ttk, filedialog
    from tkinter.scrolledtext import ScrolledText
    from ..companion.records import Records
    w = Toplevel(dash.root)
    w.title("环境感知 · 仅本窗口")
    obs = Observation()
    apps,folder,exclude,clip = (StringVar(w) for _ in range(4))
    ttk.Label(w,text="默认暂停 · 仅读指定应用的位置和前台状态、目录首层文件名与属性。仅在本窗口保留。").pack(padx=14,pady=10)
    for label,value in (("应用白名单（逗号分隔，例如 code.exe）",apps),("排除词（逗号分隔）",exclude)):
        ttk.Label(w,text=label).pack(anchor="w")
        ttk.Entry(w,textvariable=value).pack(fill="x")
    bar = ttk.Frame(w)
    bar.pack(fill="x")
    ttk.Label(w,textvariable=folder).pack()
    ttk.Label(w,textvariable=clip).pack()
    view = ScrolledText(w,width=85,height=16)
    view.pack(fill="both",expand=True)
    job = None

    def pause():
        nonlocal job
        obs.paused = True
        if job is not None:
            w.after_cancel(job)
            job = None
        w.title("环境感知 · 已暂停")

    def clear():
        pause()
        obs.clear()
        view.delete("1.0","end")
        clip.set("")

    def read(continuous=False):
        nonlocal job
        pause()
        obs.paused = False
        try:
            projects = []
            if folder.get():
                db = Records(dash.data/"companion.sqlite3")
                projects = [(t,db.get("project","local",k)["tags"]) for k,_,t in db.rows("project","local")]
            words = lambda v: [s.strip() for s in re.split("[,，]",v.get()) if s.strip()]
            result = obs.sample(words(apps),folder.get(),words(exclude),projects)
            if continuous:
                w.title("环境感知 · 每 15 秒采样中")
                job = w.after(15000,lambda:read(True))
            else:
                pause()
        except Exception as e:
            pause()
            result = str(e)
        view.delete("1.0","end")
        view.insert("end",result)

    def clipboard():
        import ctypes as ct
        clip.set("剪贴板类型 · "+formats(ct.windll.user32.IsClipboardFormatAvailable)
                 if os.name=="nt" else "剪贴板类型仅支持 Windows")

    for v in (apps,folder,exclude):
        v.trace_add("write",lambda *_:clear())
    def choose():
        pause()
        folder.set(filedialog.askdirectory(parent=w) or "")
    for title,fn in [("选目录",choose),("取消目录",lambda:folder.set("")),("采样一次",read),
                     ("每15秒采样",lambda:read(True)),("暂停",pause),("清空记录",clear),("查看剪贴板类型",clipboard)]:
        ttk.Button(bar,text=title,command=fn).pack(side="left")
    w.protocol("WM_DELETE_WINDOW",lambda:(clear(),w.destroy()))
