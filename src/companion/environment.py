"""Local workspace layouts and opt-in, point-in-time system comparisons."""
import ctypes as ct
from ctypes import wintypes as wt

from ..everyday import devices
from ..system_tools import diagnose, snapshot
from ..system_tools.report import Entry, Report


def collect(check):
    def load():
        import psutil
        yield Entry("即时负载","cpu","CPU（半秒）",f"{psutil.cpu_percent(interval=.5)}%")
        yield Entry("即时负载","ram","内存",f"{psutil.virtual_memory().percent}%")
    perf = Report()
    perf.collect("即时负载",load)
    groups, notes = {}, []
    for fn in (lambda:snapshot.capture(check),diagnose.update_report,diagnose.storage_report,lambda:perf):
        check()
        report = fn()
        groups.update(report.state())
        notes.extend(report.notes)
    return groups,notes


def topology():
    return sorted([[s.device,list(s.work),s.scale,s.primary] for s in devices.screens()])


def bounds(selection):
    user = devices.Windows().user
    user.GetWindowRect.argtypes = [wt.HWND,ct.POINTER(wt.RECT)]
    user.IsZoomed.argtypes = [wt.HWND]
    user.IsIconic.argtypes = [wt.HWND]
    hwnd = selection[0].hwnd
    r = wt.RECT()
    if (selection not in devices.windows() or user.IsZoomed(hwnd) or user.IsIconic(hwnd)
            or not user.GetWindowRect(hwnd,ct.byref(r))):
        raise ValueError("请将窗口还原为普通窗口并重新选择。")
    return devices.rectangle(r)


def visible(rect, screens):
    x,y,r,b = rect
    return (all(type(v) is int for v in rect) and 40<=r-x<=32768 and 40<=b-y<=32768
            and any(min(r,right)-max(x,left)>=40 and top-16<=y<=bottom-32 for _,(left,top,right,bottom),_,_ in screens))


def capture(selected):
    screens = topology()
    items = {}
    if not 1<=len(selected)<=8:
        raise ValueError("请选择 1–8 个窗口。")
    for row in selected:
        name = row[0].executable.casefold()
        rect = bounds(row)
        if name in items or not visible(rect,screens):
            raise ValueError("每个程序只选一个窗口，且标题栏需要在可见区域。")
        items[name] = list(rect)
    return dict(screens=screens,items=items)


def plan(data, choose):
    screens = topology()
    if screens!=data["screens"]:
        raise ValueError("显示器、缩放或工作区变化，请重新保存布局。")
    current = devices.windows()
    moves = []
    for exe,target in data["items"].items():
        rows = [r for r in current if r[0].executable.casefold()==exe]
        if not rows or not visible(target,screens):
            raise ValueError("请打开并还原对应窗口，再重试。"+exe)
        row = rows[0] if len(rows)==1 else choose(rows)
        if row not in rows:
            raise ValueError("已取消选择。")
        moves.append((row,bounds(row),tuple(target)))
    return moves


def apply(moves, screens, reverse, *, confirmed=False):
    if confirmed is not True or topology()!=screens or any(bounds(row)!=old for row,old,_ in moves):
        raise ValueError("未授权或布局已变，请重新预览。")
    for row,old,new in moves:
        if old==new:
            continue
        if topology()!=screens or not visible(new,screens):
            raise ValueError("显示器或工作区变化。")
        before,actual = devices.place(row,new,expected=old)
        reverse.insert(0,(row,actual,before))
        if actual!=new:
            raise ValueError("应用限制了尺寸，已停止，请检查已移动的窗口。")
