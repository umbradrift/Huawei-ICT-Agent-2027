"""On-demand device inventory, display layout and volume operations on the Tk thread."""

import ctypes as ct
import math
import os
import subprocess
import time
from array import array
from ctypes import wintypes as wt
from dataclasses import dataclass

from ..assistant.machine import windows
from ..windows_game_capture import MonitorInfo, Windows
from ..windows_settings import require_windows


def peripheral_report(probe):
    entries = []
    hints = {
        10: "无法启动，核对连接和设备属性",
        22: "处于禁用状态，请核对是否主动关闭",
        28: "驱动未安装，请向厂商核实",
        43: "设备报告错误，检查供电和连接",
    }
    try:
        items = probe("peripherals")
        for r in items:
            status = r["code"]
            info = hints.get(status, "无异常码" if status == 0 else "在设备管理器核对状态")
            entries.append(f"{r['kind']} · {r['name']} · {status} · {info}")
        if len(items) == 250:
            entries.append("仅返回前 250 项。")
    except (OSError, ValueError, KeyError, TypeError, subprocess.SubprocessError):
        entries.append("未取得即插即用设备清单。")
    try:
        for r in probe("printers"):
            entries.append(
                "打印队列 · "
                + r["name"]
                + (" · 默认" if r["default"] else "")
                + (" · 脱机，请核对网络和队列" if r["offline"] else " · 未标记脱机")
            )
    except (OSError, ValueError, KeyError, TypeError, subprocess.SubprocessError):
        entries.append("未取得打印队列状态。")
    return entries


class Mode(ct.Structure):
    """DEVMODEW display variant through dmDisplayFrequency and the remaining DWORDs."""

    _fields_ = [
        ("name", wt.WCHAR * 32),
        ("spec", wt.WORD),
        ("driver", wt.WORD),
        ("size", wt.WORD),
        ("extra", wt.WORD),
        ("fields", wt.DWORD),
        ("display", wt.DWORD * 4),
        ("options", wt.WORD * 5),
        ("form", wt.WCHAR * 32),
        ("pixels", wt.WORD),
        ("bits", wt.DWORD),
        ("width", wt.DWORD),
        ("height", wt.DWORD),
        ("flags", wt.DWORD),
        ("hz", wt.DWORD),
        ("tail", wt.DWORD * 8),
    ]


@dataclass(frozen=True)
class Screen:
    device: str
    rect: tuple
    work: tuple
    primary: bool
    resolution: tuple
    hz: int
    scale: int

    def describe(self):
        w, h = self.resolution
        return (
            f"{self.device} · {'主屏' if self.primary else '副屏'} · "
            f"{str(w) + '×' + str(h) if w and h else '分辨率未知'} · "
            f"{str(self.hz) + ' Hz' if self.hz > 1 else '刷新率未知'} · "
            f"缩放参考 {str(self.scale) + '%' if self.scale else '未知'} · 桌面坐标 {self.rect}"
        )


def rectangle(r):
    return r.left, r.top, r.right, r.bottom


def screens():
    require_windows()
    user = Windows().user
    cb = ct.WINFUNCTYPE(wt.BOOL, wt.HMONITOR, wt.HDC, ct.POINTER(wt.RECT), wt.LPARAM)
    user.EnumDisplayMonitors.argtypes = [wt.HDC, ct.c_void_p, cb, wt.LPARAM]
    user.EnumDisplaySettingsW.argtypes = [wt.LPCWSTR, wt.DWORD, ct.POINTER(Mode)]
    handles = []

    @cb
    def visit(handle, hdc, rect, extra):
        handles.append(handle)
        return True

    if not user.EnumDisplayMonitors(None, None, visit, 0) or not handles:
        raise OSError("无法枚举显示器。")
    result = []
    for handle in handles:
        info, mode = MonitorInfo(), Mode()
        info.size, mode.size = ct.sizeof(info), ct.sizeof(mode)
        if not user.GetMonitorInfoW(handle, ct.byref(info)):
            raise OSError("显示器已变化。")
        if not user.EnumDisplaySettingsW(info.device, 0xFFFFFFFF, ct.byref(mode)):
            mode = Mode()
        x, y = wt.UINT(), wt.UINT()
        scale = 0
        try:
            dpi = ct.WinDLL("shcore").GetDpiForMonitor
            dpi.argtypes = [wt.HMONITOR, ct.c_int, ct.POINTER(wt.UINT), ct.POINTER(wt.UINT)]
            if dpi(handle, 0, ct.byref(x), ct.byref(y)) == 0:
                scale = round(x.value * 100 / 96)
        except (OSError, AttributeError):
            pass
        result.append(
            Screen(
                info.device,
                rectangle(info.monitor),
                rectangle(info.work),
                bool(info.flags & 1),
                (mode.width, mode.height),
                mode.hz,
                scale,
            )
        )
    return result


def placement(screen, layout):
    x, y, right, bottom = screen.work
    half = (right + x) // 2
    if layout == "左半屏":
        right = half
    elif layout == "右半屏":
        x = half
    elif layout != "铺满工作区":
        raise ValueError("未知布局。")
    return x, y, right, bottom


def place(selection, target, expected=None):
    win, _ = selection
    api = Windows()
    user = api.user
    user.GetWindowRect.argtypes = [wt.HWND, ct.POINTER(wt.RECT)]
    user.MoveWindow.argtypes = [wt.HWND, ct.c_int, ct.c_int, ct.c_int, ct.c_int, wt.BOOL]
    user.IsZoomed.argtypes = [wt.HWND]
    r = wt.RECT()
    if selection not in windows() or user.IsZoomed(win.hwnd) or not user.GetWindowRect(win.hwnd, ct.byref(r)):
        raise ValueError("请还原窗口后重选，并检查窗口标题。")
    before = rectangle(r)
    if expected and expected != before:
        raise ValueError("窗口已被移动，不覆盖新布局。")
    x, y, right, bottom = target
    if api.bind(win.hwnd) != win or not user.MoveWindow(win.hwnd, x, y, right - x, bottom - y, True):
        raise OSError("移动未获系统允许。")
    if api.bind(win.hwnd) != win or not user.GetWindowRect(win.hwnd, ct.byref(r)):
        raise OSError("无法复核窗口。")
    return before, rectangle(r)


def sessions():
    require_windows()
    import psutil
    from comtypes import COMError
    from pycaw.pycaw import AudioUtilities

    result = {}
    for s in AudioUtilities.GetAllSessions():
        try:
            if not s.ProcessId or s.ProcessId == os.getpid() or not s.InstanceIdentifier:
                continue
            volume = s.SimpleAudioVolume
            result[(s.InstanceIdentifier, s.ProcessId)] = (
                s.Process.name(),
                round(volume.GetMasterVolume() * 100),
                bool(volume.GetMute()),
                volume,
            )
        except (COMError, psutil.Error, AttributeError, OSError):
            # Short-lived sound sessions can vanish between enumeration and inspection.
            pass
    return result


def adjust(key, expected, target):
    if type(target) is not int or not 0 <= target <= 100:
        raise ValueError("音量范围是 0 到 100。")
    current = sessions().get(key)
    if not current or current[:3] != expected:
        raise ValueError("应用、会话或音量已改变，请刷新。")
    current[3].SetMasterVolume(target / 100, None)
    after = sessions().get(key)
    if not after or abs(after[1] - target) > 1 or after[2] != expected[2]:
        raise ValueError("无法确认实际音量，请在系统混音器核实。")
    return after[:3]


def microphone(device=None):
    import sounddevice as sd

    info = sd.query_devices(device, "input")
    rate = int(info["default_samplerate"])
    if not 8000 <= rate <= 384000:
        raise ValueError("不支持当前采样率。")
    peak, overflow = 0, False
    with sd.RawInputStream(device=device, channels=1, samplerate=rate, dtype="int16") as stream:
        for _ in range(20):
            data, lost = stream.read(rate // 10)
            overflow |= lost
            samples = array("h")
            samples.frombytes(data)
            peak = max(peak, max((abs(v) for v in samples), default=0))
    result = (
        f"峰值 {20 * math.log10(peak / 32768):.1f} dBFS" if peak else "未检测到输入电平，请核对权限与静音"
    )
    return f"{info['name']} · {result}" + (" · 有采样丢失" if overflow else "") + "。未保存或上传音频。"


def test_tone():
    require_windows()
    import winsound

    winsound.MessageBeep()
    time.sleep(0.2)
    return "已请求系统提示音。若未听到，请核对默认输出、系统提示音和混音器静音状态。"
