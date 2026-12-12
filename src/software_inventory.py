"""Read-only Windows application evidence and a local change ledger."""
from contextlib import closing
from dataclasses import asdict, dataclass
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import sqlite3
import time

UNINSTALL = r"Software\Microsoft\Windows\CurrentVersion\Uninstall"
GROUPS = {
    "压缩工具": ("7-zip", "winrar", "bandizip", "peazip", "好压", "360压缩"),
    "浏览器": ("google chrome", "firefox", "microsoft edge", "brave", "vivaldi"),
    "播放器": ("vlc media", "potplayer", "mpv", "mediaplayer", "mpc-hc"),
    "PDF 阅读": ("sumatrapdf", "acrobat reader", "foxit pdf", "福昕阅读器"),
    "办公软件": ("libreoffice", "microsoft office", "wps office", "金山办公"),
    "游戏启动器": ("steam", "epic games launcher", "gog galaxy", "ubisoft connect"),
    "开发工具": ("visual studio code", "pycharm", "intellij idea", "git for windows"),
    "共享组件": ("redistributable", "webview2", ".net runtime", "desktop runtime", "windows sdk"),
}
PROTECTED = re.compile(
    r"driver|驱动|firmware|runtime|redistributable|webview|security|antivirus|defender|"
    r"firewall|防火墙|杀毒|安全中心|卫士|endpoint protection|windows sdk|desktopappinstaller|"
    r"microsoft\.appinstaller|microsoft\.vcredist|microsoft\.dotnet|anticheat", re.I)


def category(name):
    for group, aliases in GROUPS.items():
        if any(k in name.casefold() for k in aliases):
            return group
    return "未分类"


def clean(value, limit=180):
    if not isinstance(value, str):
        return ""
    return "".join(c for c in value if c.isprintable()).strip()[:limit]


@dataclass(frozen=True)
class App:
    key: str
    name: str
    version: str = ""
    publisher: str = ""
    location: str = ""
    size_kb: int = 0
    date: str = ""
    scope: str = ""

    @property
    def group(self):
        return category(self.name)


def inventory():
    if os.name != "nt":
        raise OSError("读取软件清单需要 Windows。")
    import winreg
    apps, errors = {}, []
    for hive, label, view in ((winreg.HKEY_LOCAL_MACHINE, "所有用户 64", winreg.KEY_WOW64_64KEY),
                              (winreg.HKEY_LOCAL_MACHINE, "所有用户 32", winreg.KEY_WOW64_32KEY),
                              (winreg.HKEY_CURRENT_USER, "当前用户", 0)):
        try:
            with winreg.OpenKey(hive, UNINSTALL, 0, winreg.KEY_READ | view) as base:
                for index in range(winreg.QueryInfoKey(base)[0]):
                    try:
                        sub = winreg.EnumKey(base, index)
                        with winreg.OpenKey(base, sub, 0, winreg.KEY_READ | view) as reg:
                            def value(field):
                                try:
                                    return winreg.QueryValueEx(reg, field)[0]
                                except FileNotFoundError:
                                    return None

                            name = clean(value("DisplayName"))
                            if not name or value("SystemComponent") == 1 or value("ParentKeyName"):
                                continue
                            key = sha256((label + "\0" + sub.casefold()).encode()).hexdigest()
                            size = value("EstimatedSize")
                            apps[key] = App(key, name, clean(value("DisplayVersion")), clean(value("Publisher")),
                                            clean(value("InstallLocation"), 1024),
                                            size if type(size) is int and size > 0 else 0,
                                            clean(value("InstallDate"), 10), label)
                    except OSError:
                        errors.append(label)
        except FileNotFoundError:
            continue
        except OSError:
            errors.append(label)
    return sorted(apps.values(), key=lambda item: item.name.casefold()), len(errors)


class SoftwareLog:
    def __init__(self, path):
        self.path = path
        with closing(sqlite3.connect(path)) as db, db:
            db.executescript("""
                CREATE TABLE IF NOT EXISTS snapshots (
                  id INTEGER PRIMARY KEY, stamp REAL, data TEXT);
                CREATE TABLE IF NOT EXISTS changes (
                  id INTEGER PRIMARY KEY, stamp REAL, kind TEXT, target TEXT, result TEXT);
            """)

    def last(self):
        with closing(sqlite3.connect(self.path)) as db:
            row = db.execute("SELECT stamp,data FROM snapshots ORDER BY id DESC LIMIT 1").fetchone()
        if row is None:
            return None, []
        return row[0], [App(**a) for a in json.loads(row[1])]

    def record(self, apps, skipped=0):
        if skipped or not apps:
            return []
        stamp, previous = self.last()
        old, new = ({a.key: a for a in rows} for rows in (previous, apps))
        events = []
        if stamp is not None:
            for key, a in new.items():
                if key not in old:
                    events.append(("新出现", a.name, a.version))
                elif old[key].version != a.version:
                    events.append(("版本变化", a.name, f"{old[key].version} → {a.version}"))
            for key in old.keys() - new.keys():
                events.append(("不再列出", old[key].name, old[key].version))
        now = time.time()
        with closing(sqlite3.connect(self.path)) as db, db:
            db.execute("INSERT INTO snapshots(stamp,data) VALUES (?,?)",
                       (now, json.dumps([asdict(a) for a in apps], ensure_ascii=False)))
            db.execute("DELETE FROM snapshots WHERE id NOT IN (SELECT id FROM snapshots ORDER BY id DESC LIMIT 2)")
            db.executemany("INSERT INTO changes(stamp,kind,target,result) VALUES (?,?,?,?)",
                           [(now, *event) for event in events])
            self._trim(db)
        return events

    def audit(self, kind, target, result):
        with closing(sqlite3.connect(self.path)) as db, db:
            db.execute("INSERT INTO changes(stamp,kind,target,result) VALUES (?,?,?,?)",
                       (time.time(), kind, target, result))
            self._trim(db)

    @staticmethod
    def _trim(db):
        db.execute("DELETE FROM changes WHERE id NOT IN (SELECT id FROM changes ORDER BY id DESC LIMIT 2000)")

    def history(self):
        return self.read_history(self.path)

    @staticmethod
    def read_history(path):
        with closing(sqlite3.connect(Path(path).resolve().as_uri() + "?mode=ro", uri=True)) as db:
            return db.execute("SELECT stamp,kind,target,result FROM changes ORDER BY id DESC LIMIT 200").fetchall()


def observations(apps, events):
    lines = ["按名称粗分用途。同类应用可共存，更新或重装也可能产生新增记录。"]
    for group in GROUPS:
        names = sorted({a.name for a in apps if a.group == group})
        if len(names) >= 2:
            lines.append(group + "  " + "、".join(names[:12]))
    added = [name for kind, name, _ in events if kind == "新出现"]
    if len(added) >= 2:
        lines.append("两次扫描之间同时新增，建议核对是否自愿安装（不能证明捆绑）\n" + "、".join(added[:30]))
    return "\n\n".join(lines)


def attach_software(report, log):
    """Correlate directory evidence locally. Never elevate a clue to a cleanup candidate."""
    stamp, apps = log.last()
    if not stamp:
        return
    prefix = time.strftime("%m-%d %H:%M", time.localtime(stamp))
    notes = []
    for name, amount, original in report.clues:
        folder = report.root / name
        match = next((a for a in apps if a.location and Path(a.location).is_absolute()
                      and folder.is_relative_to(Path(a.location)) and len(Path(a.location).parts) >= 3), None)
        if match:
            reason = f"位于 {match.name} 的登记安装目录内，请保留"
        else:
            leaf = folder.name.casefold()
            match = next((a for a in apps if len(leaf) >= 4 and leaf in a.name.casefold()), None)
            reason = f"名称接近 {match.name}，归属待核实" if match else "未匹配安装清单"
        notes.append((name, amount, f"{prefix} 清单 · {reason}。{original}"))
    report.clues = notes
