"""Bounded, local disk accounting. A report grants no write capability."""
from collections import Counter, defaultdict
from dataclasses import dataclass, field, replace
from functools import lru_cache
from heapq import nlargest
import os
from pathlib import Path
import re
import shutil
import stat
import time

from .file_agent import _checked_path, _identity
from .file_insights import MIB, read_checked

DAY = 86400
GIB = 1024 * MIB
HOLD = ".ict-space-"
ARCHIVES = {".zip", ".7z", ".rar", ".iso"}
MEDIA = {".mp4", ".mkv", ".avi", ".webm", ".mov", ".m4v"}
SYSTEM = {"windows", "windows.old", "program files", "program files (x86)", "programdata",
          "system volume information", "$recycle.bin", "recovery", "system32", "winsxs",
          "windowsapps", "boot", "efi", "msocache", "$windows.~bt"}
PERSONAL = {"saved games", "savedgames", "saves", "save", "savegames", "userdata", "存档",
            "mods", "modpacks", ".minecraft", "documents", "文档", "desktop", "桌面", "pictures",
            "照片", "图片", "backup", "backups", "备份", "onedrive", ".ssh", "ictagent",
            ".git", "node_modules", ".venv", "projects", "source", "游戏存档"}
PROJECT = {".git", "pyproject.toml", "package.json", "go.mod", "cargo.toml", "pom.xml",
           "project.godot", "cmakelists.txt"}
CACHE = {"gpucache", "code cache", "shadercache", "d3dscache", "dxcache", "glcache"}
DOWNLOADS = {"downloads", "下载"}
CATEGORIES = {"temp": "旧临时文件", "cache": "旧图形或浏览器缓存", "duplicate": "重复下载包",
              "media": "视频", "archive": "压缩包与镜像", "game": "游戏资源", "system": "系统与软件",
              "protected": "个人与受保护数据", "app": "应用数据", "other": "其他", "held": "已暂存"}


def size(value):
    sign = "-" if value < 0 else ""
    amount = abs(value)
    for unit in ("B", "KiB", "MiB", "GiB", "TiB"):
        if amount < 1024 or unit == "TiB":
            return f"{sign}{amount:.1f} {unit}" if unit != "B" else f"{sign}{amount} B"
        amount /= 1024


def disk_request(text):
    return bool(re.search(r"^/disk(?:\s|$)|(?:[a-z]盘|磁盘|硬盘|存储空间).{0,14}(?:清理|满了|爆满|占用|剩余|不够|不足|没空间|分析|瘦身|快满)|"
                          r"(?:清理|分析|检查|扫描|腾出).{0,6}(?:[a-z]盘|磁盘|硬盘|存储空间)", text.strip(), re.I))


def root_path(value):
    path = Path(value).absolute()
    if ".." in path.parts or not path.is_dir():
        raise ValueError("请选择有效的本机目录")
    if os.name == "nt":
        import ctypes
        if ctypes.windll.kernel32.GetDriveTypeW(str(path.anchor)) not in (2, 3):
            raise ValueError("仅支持本机固定磁盘和移动磁盘")
    _checked_path(Path(path.anchor), path)
    return path.resolve(strict=True)


def allocation(path, info):
    """Estimated storage, not an entitlement to this much additional free space."""
    if os.name != "nt":
        return getattr(info, "st_blocks", (info.st_size + 511)//512) * 512
    import ctypes as ct
    high = ct.c_uint32()
    ct.set_last_error(0)
    low = _compressed_size()(str(path), ct.byref(high))
    if low == 0xffffffff and ct.get_last_error():
        return None
    return (high.value << 32) | low


@lru_cache(maxsize=1)
def _compressed_size():
    import ctypes as ct
    function = ct.WinDLL("kernel32", use_last_error=True).GetCompressedFileSizeW
    function.argtypes = [ct.c_wchar_p, ct.POINTER(ct.c_uint32)]
    function.restype = ct.c_uint32
    return function


def classify(path, info, now, project=False):
    parts = {part.casefold() for part in path.parent.parts}
    ext = path.suffix.casefold()
    age = now - info.st_mtime
    if path.name.startswith(HOLD):
        return "held"
    if parts & SYSTEM or path.name.casefold() in {"pagefile.sys", "hiberfil.sys", "swapfile.sys"}:
        return "system"
    if project or parts & PERSONAL or any(p.startswith("onedrive") for p in parts):
        return "protected"
    if parts & {"steamapps", "gog games", "epic games", "xboxgames", "games"}:
        return "game"
    if (info.st_nlink != 1 or not info.st_ino or getattr(info, "st_file_attributes", 0) & 0x4007
            or path.name.startswith(".")):
        return "protected"
    temp = path.parent.name.casefold() in {"temp", "tmp"} or ("appdata" in parts and "temp" in parts)
    if temp and age >= 7*DAY and ext in {".tmp", ".temp", ".dmp"}:
        return "temp"
    if parts & CACHE and age >= 30*DAY and (ext in {".bin", ".cache", ".tmp"} or
                                          re.fullmatch(r"f_[0-9a-f]{6,12}", path.name.casefold())):
        return "cache"
    if parts & {"appdata", "localappdata"}:
        return "app"
    return "archive" if ext in ARCHIVES else "media" if ext in MEDIA else "other"


@dataclass(frozen=True)
class Item:
    relative: str
    identity: tuple
    kind: str
    keeper: str = ""
    storage: int | None = None

    @property
    def length(self):
        return self.identity[2]

    @property
    def reason(self):
        if self.kind == "temp":
            return "临时目录中至少 7 天未修改的临时文件或转储，仍可能用于故障诊断"
        if self.kind == "cache":
            return "缓存目录中至少 30 天未修改，重建可能引起短暂卡顿"
        if self.kind == "duplicate":
            return "SHA-256 一致，保留 " + self.keeper
        return CATEGORIES[self.kind] + " · 仅分析"


@dataclass
class Report:
    root: Path
    root_id: tuple
    at: float
    total: int
    free: int
    files: int = 0
    folders: Counter = field(default_factory=Counter)
    categories: Counter = field(default_factory=Counter)
    skipped: Counter = field(default_factory=Counter)
    candidates: list = field(default_factory=list)
    largest: list = field(default_factory=list)
    clues: list = field(default_factory=list)
    trend: dict = field(default_factory=dict)
    truncated: bool = False

    @property
    def logical(self):
        return sum(self.categories.values())


def checked(root, item):
    path = root / item.relative
    info = _checked_path(root, path)
    if not stat.S_ISREG(info.st_mode) or _identity(info) != item.identity or info.st_nlink != 1:
        raise ValueError(f"文件已变化或有其他硬链接，请重新扫描：{item.relative}")
    return path, info


def hash_item(root, item):
    path, info = checked(root, item)
    return read_checked(root, path, info, item.length, digest=True)


def _bucket(relative):
    # Non-overlapping buckets retain app and game names without keeping a file list.
    parts = relative.parts[:-1]
    if not parts:
        return "（根目录文件）"
    labels = [p.casefold() for p in parts]
    for marker, extra in (("appdata", 3), ("steamapps", 3), ("epic games", 2), ("games", 2)):
        if marker in labels:
            return "/".join(parts[:labels.index(marker)+extra])
    return "/".join(parts[:3 if labels[0] == "users" else 2])


def _scan_entries(report, budget, cancel, progress, exclude):
    stack = [(report.root, False)]
    visited = 0
    while stack:
        directory, project = stack.pop()
        if cancel():
            raise InterruptedError("扫描已取消")
        children = []
        try:
            _checked_path(report.root, directory)
            with os.scandir(directory) as entries:
                for entry in entries:
                    visited += 1
                    if visited > budget:
                        report.truncated = True
                        report.skipped["达到条目上限，建议分目录扫描"] += 1
                        return
                    if visited % 256 == 0:
                        if cancel():
                            raise InterruptedError("扫描已取消")
                        progress(visited)
                    if entry.name.casefold() in PROJECT:
                        project = True
                    try:
                        info = os.lstat(entry.path)
                    except OSError:
                        report.skipped["不可访问"] += 1
                        continue
                    flags = getattr(info, "st_file_attributes", 0)
                    if stat.S_ISLNK(info.st_mode) or flags & 0x441400 or info.st_dev != report.root_id[0]:
                        report.skipped["链接、云占位或跨卷"] += 1
                        continue
                    path = Path(entry.path)
                    if path == exclude:
                        continue
                    children.append((path, info))
        except OSError:
            report.skipped["目录不可读"] += 1
            continue
        for path, info in children:
            if stat.S_ISDIR(info.st_mode):
                stack.append((path, project))
            elif stat.S_ISREG(info.st_mode) and info.st_size:
                yield path, info, project


def _duplicates(report, by_size, cancel, hash_budget):
    for length in sorted(by_size, reverse=True):
        items = by_size[length]
        if len(items) < 2:
            continue
        keep = {}
        for item in sorted(items, key=lambda f: (f.identity[3], f.relative)):
            if cancel():
                raise InterruptedError("扫描已取消")
            if length > hash_budget:
                report.skipped["下载包超出哈希预算"] += 1
                continue
            hash_budget -= length
            try:
                digest = hash_item(report.root, item)
            except (OSError, ValueError):
                report.skipped["下载包不可核验"] += 1
                continue
            if digest in keep:
                report.candidates.append(replace(item, kind="duplicate", keeper=keep[digest]))
                report.categories["duplicate"] += length
                report.categories["archive"] -= length
            else:
                keep[digest] = item.relative


def scan(root, *, now=None, duplicates=False, cancel=lambda: False, progress=lambda n: None,
         budget=750_000, hash_budget=4*GIB, exclude=None):
    root = root_path(root)
    usage = shutil.disk_usage(root)
    report = Report(root, _identity(root.stat())[:2], time.time() if now is None else now,
                    usage.total, usage.free)
    seen, by_size, large = set(), defaultdict(list), []
    # Do not keep an inventory of every file in a drive.
    for path, info, project in _scan_entries(report, budget, cancel, progress, exclude):
        if info.st_nlink > 1:
            key = info.st_dev, info.st_ino
            if key in seen:
                report.skipped["重复硬链接"] += 1
                continue
            seen.add(key)
        rel = path.relative_to(root)
        kind = classify(path, info, report.at, project)
        item = Item(rel.as_posix(), _identity(info), kind)
        report.files += 1
        report.categories[kind] += item.length
        report.folders[_bucket(rel)] += item.length
        if kind in {"temp", "cache"}:
            report.candidates.append(item)
        if duplicates and kind == "archive" and DOWNLOADS.intersection(p.casefold() for p in path.parent.parts):
            by_size[item.length].append(item)
        large.append(item)
        if len(large) > 2048:
            large = nlargest(80, large, key=lambda i: i.length)
    if cancel():
        raise InterruptedError("扫描已取消")
    if duplicates:
        _duplicates(report, by_size, cancel, hash_budget)
    report.largest = nlargest(80, large, key=lambda i: i.length)
    if len(report.candidates) > 500:
        report.skipped["候选仅展示最大的 500 项"] += len(report.candidates) - 500
    candidates = nlargest(500, report.candidates, key=lambda i: i.length)
    report.candidates = []
    for item in candidates:
        try:
            path, info = checked(root, item)
            report.candidates.append(replace(item, storage=allocation(path, info)))
        except (OSError, ValueError):
            report.skipped["候选已变化"] += 1
    for name, amount in report.folders.most_common():
        if amount < 100*MIB:
            break
        folder = root / name
        parts = {p.casefold() for p in folder.parts}
        if not parts & {"appdata", "steamapps", "games", "epic games"}:
            continue
        why = "请对照安装清单，卸载后也可能保留存档和配置"
        if "steamapps" in parts:
            why = "优先使用游戏库检查或迁移，勿直接删目录"
            if folder.parent.name.casefold() == "downloading" and folder.name.isdecimal():
                manifest = folder.parent.parent / f"appmanifest_{folder.name}.acf"
                if manifest.is_relative_to(root) and not os.path.lexists(manifest):
                    why = "下载目录未发现对应清单，可能仍在下载或更新，先核对客户端队列"
        elif folder.name.casefold().endswith((".old", ".bak", "_old")):
            why = "疑似历史版本目录，需核对当前安装和备份用途"
        report.clues.append((name, amount, why))
    return report
