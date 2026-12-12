"""Register a single selected file for a read-only Restart Manager query."""
import ctypes as ct
from ctypes import wintypes as wt
from pathlib import Path
import stat

from ..disk_space import root_path
from ..file_agent import _checked_path, _identity
from ..windows_settings import checked, require_windows
from .report import Entry, Report


class Process(ct.Structure):
    _fields_ = [("pid", wt.DWORD), ("start", wt.FILETIME)]


class Info(ct.Structure):
    _fields_ = [("process", Process), ("name", wt.WCHAR * 256), ("service", wt.WCHAR * 64),
                ("kind", ct.c_int), ("status", wt.ULONG), ("session", wt.DWORD), ("restartable", wt.BOOL)]


def restart_manager(path):
    require_windows()
    api = ct.WinDLL("Rstrtmgr.dll", winmode=0x800)
    dp, up = ct.POINTER(wt.DWORD), ct.POINTER(wt.UINT)
    api.RmStartSession.argtypes = [dp, wt.DWORD, wt.LPWSTR]
    api.RmRegisterResources.argtypes = [wt.DWORD, wt.UINT, ct.POINTER(wt.LPCWSTR),
                                       wt.UINT, ct.c_void_p, wt.UINT, ct.c_void_p]
    api.RmGetList.argtypes = [wt.DWORD, up, up, ct.POINTER(Info), dp]
    api.RmEndSession.argtypes = [wt.DWORD]
    handle = wt.DWORD()
    key = ct.create_unicode_buffer(33)
    checked(api.RmStartSession(ct.byref(handle), 0, key))
    try:
        names = (wt.LPCWSTR * 1)(str(path))
        checked(api.RmRegisterResources(handle, 1, names, 0, None, 0, None))
        needed, count, why = wt.UINT(), wt.UINT(), wt.DWORD()
        buf = None
        for _ in range(4):
            result = api.RmGetList(handle, ct.byref(needed), ct.byref(count), buf, ct.byref(why))
            if result == 234:  # ERROR_MORE_DATA; the list can change between calls
                if not 1 <= needed.value <= 512:
                    raise ValueError("相关进程数量超出范围。")
                count.value = needed.value
                buf = (Info * count.value)()
                continue
            checked(result)
            return [(i.process.pid, i.name or i.service or "未知应用", i.kind) for i in (buf or [])[:count.value]]
        raise ValueError("相关进程持续变化，请关闭正在读写的应用后重试。")
    finally:
        api.RmEndSession(handle)


def inspect_file(value, lookup=restart_manager):
    path = Path(value).absolute()
    root = root_path(path.parent)
    info = _checked_path(root, path)
    if not stat.S_ISREG(info.st_mode):
        raise ValueError("仅检查一个普通本机文件。")
    related = lookup(path)
    if _identity(_checked_path(root, path)) != _identity(info):
        raise ValueError("查询期间文件已改变，请重选。")
    report = Report(complete={"文件属性", "关联程序"})
    readonly = bool(getattr(info, "st_file_attributes", 0) & 1 or not info.st_mode & stat.S_IWUSR)
    report.rows.append(Entry("文件属性", "file", path.name, "只读" if readonly else "没有只读标记",
                             "文件属性不代表目录授权。还应检查目标是否重名、是否可写及同步状态。"))
    for pid, name, kind in related:
        advice = ("系统服务或关键进程，请先保存工作，交给系统处理。" if kind in (3, 1000)
                  else "先保存修改，在应用中关闭相关文件或预览窗格，再复查。")
        report.rows.append(Entry("关联程序", str(pid), name, f"PID {pid}", advice))
    report.notes.append("仅列出系统报告的关联程序，不能据此确定哪个程序持有排他锁。不会结束进程或改动文件。")
    if not related:
        report.notes.append("未发现关联程序。还可能由权限、路径长度、同步或短暂占用引起。")
    return report
