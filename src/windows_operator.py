"""Verified foreground window and opt-in, one-shot hardware input fallback."""
import ctypes as ct
from ctypes import wintypes as wt
from dataclasses import asdict
from io import BytesIO
import json
import os
from pathlib import Path
import subprocess
import sys
from time import monotonic

from .desktop_operator import BLOCKED, Frame, Halt, KEYS
from .game_capture import MAX_IMAGE_BYTES
from .windows_game_capture import Windows, grab


class Mouse(ct.Structure):
    _fields_ = [("x", wt.LONG), ("y", wt.LONG), ("data", wt.DWORD), ("flags", wt.DWORD),
                ("time", wt.DWORD), ("extra", ct.c_size_t)]


class Keyboard(ct.Structure):
    _fields_ = [("vk", wt.WORD), ("scan", wt.WORD), ("flags", wt.DWORD), ("time", wt.DWORD),
                ("extra", ct.c_size_t)]


class Data(ct.Union):
    _fields_ = [("mouse", Mouse), ("keyboard", Keyboard)]


class Input(ct.Structure):
    _fields_ = [("type", wt.DWORD), ("data", Data)]


def bind():
    if os.name != "nt":
        raise Halt("绑定需要 Windows 桌面。")
    windows = Windows()
    target = windows.bind(windows.foreground())
    if not target or target.pid == os.getpid() or target.executable.casefold() in BLOCKED:
        raise Halt("请选择普通应用窗口，不支持助手自身、终端和凭据工具。")
    return target


class Operator:
    def __init__(self, window, stopped, status):
        self.target, self.stopped, self.status = window, stopped, status
        self.name = f"{window.executable} · PID {window.pid} · HWND {window.hwnd}"
        self.windows = Windows()
        self.user = self.windows.user
        for name, restype, args in (
            ("WindowFromPoint", wt.HWND, [wt.POINT]),
            ("GetAncestor", wt.HWND, [wt.HWND, wt.UINT]),
            ("GetClientRect", wt.BOOL, [wt.HWND, ct.POINTER(wt.RECT)]),
            ("ScreenToClient", wt.BOOL, [wt.HWND, ct.POINTER(wt.POINT)]),
            ("SetCursorPos", wt.BOOL, [ct.c_int, ct.c_int]),
            ("GetCursorPos", wt.BOOL, [ct.POINTER(wt.POINT)]),
            ("SendInput", wt.UINT, [wt.UINT, ct.POINTER(Input), ct.c_int]),
            ("GetAsyncKeyState", ct.c_short, [ct.c_int]),
        ):
            fn = getattr(self.user, name)
            fn.restype, fn.argtypes = restype, args

    def guard(self):
        state = self.windows.inspect(self.target)
        if self.stopped() or not state or not state.foreground or not state.capture_allowed:
            raise Halt("已停止，窗口失焦、关闭、最小化或受保护。")

    def resume(self):
        self.status("请在 20 秒内切回已绑定的窗口。按 F8 停止。")
        end = monotonic() + 20
        while monotonic() < end and not self.stopped():
            if self.windows.foreground() == self.target.hwnd:
                self.guard()
                self.status("正在核对目标窗口…")
                return
            self.wait(.1)
        raise Halt("未回到绑定窗口，停止操作。")

    def wait(self, seconds):
        end = monotonic() + seconds
        from time import sleep
        while monotonic() < end:
            if self.stopped():
                raise Halt("已停止。")
            sleep(.04)

    def worker(self, **args):
        self.guard()
        data = json.dumps(dict(window=asdict(self.target), **args)).encode("ascii")
        with subprocess.Popen([sys.executable, "-m", "src.desktop_uia"], cwd=Path(__file__).resolve().parents[1],
                              stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                              creationflags=subprocess.CREATE_NO_WINDOW) as proc:
            end = monotonic() + 12
            try:
                while True:
                    try:
                        out, _ = proc.communicate(data, timeout=.12)
                        break
                    except subprocess.TimeoutExpired:
                        data = None
                        if self.stopped() or monotonic() > end:
                            raise Halt("已停止或控件响应超时，刚发出的操作可能已生效，请核对。")
            finally:
                if proc.poll() is None:
                    proc.kill()
        if proc.returncode or not out:
            raise Halt("控件进程未返回结果，请手动核对。")
        result = json.loads(out)
        if "error" in result:
            raise Halt(result["error"])
        return result

    def observe(self):
        view = self.worker()
        self.guard()
        return view

    def bounds(self):
        rect = wt.RECT()
        if self.windows.dwm.DwmGetWindowAttribute(self.target.hwnd, 9, ct.byref(rect), ct.sizeof(rect)):
            raise Halt("无法获取窗口边界。")
        return rect.left, rect.top, rect.right, rect.bottom

    def capture(self):
        from PIL import Image
        self.guard()
        bounds = self.bounds()
        data = grab("window", self.target, None)
        self.guard()
        if bounds != self.bounds() or not 0 < len(data) <= MAX_IMAGE_BYTES:
            raise Halt("截图期间窗口发生变化。")
        with Image.open(BytesIO(data), formats=["PNG"]) as source:
            if source.size != (bounds[2]-bounds[0], bounds[3]-bounds[1]) or source.width*source.height > 24000000:
                raise Halt("截图与窗口尺寸不符，不能安全定位。")
            source.thumbnail((1400, 1000))
            buf = BytesIO()
            source.convert("RGB").save(buf, "PNG")
            return Frame(buf.getvalue(), bounds, source.size)

    def verify_point(self, x, y):
        self.guard()
        hit = self.user.WindowFromPoint(wt.POINT(x, y))
        point, rect, pid = wt.POINT(x, y), wt.RECT(), wt.DWORD()
        self.user.GetWindowThreadProcessId(hit, ct.byref(pid))
        if (not hit or self.user.GetAncestor(hit, 2) != self.target.hwnd or pid.value != self.target.pid
                or not self.user.ScreenToClient(self.target.hwnd, ct.byref(point))
                or not self.user.GetClientRect(self.target.hwnd, ct.byref(rect))
                or not (0 <= point.x < rect.right and 0 <= point.y < rect.bottom)):
            raise Halt("目标不在应用内容区或被其他窗口覆盖。")

    def send(self, pair):
        if any(self.user.GetAsyncKeyState(k) & 0x8000 for k in (1, 2, 16, 17, 18, 91, 92)):
            raise Halt("检测到按键或鼠标按下，暂停输入。")
        self.guard()
        if self.user.SendInput(2, pair, ct.sizeof(Input)) != 2:
            raise Halt("系统未完整接收输入，不再重试。")

    def perform(self, reply, target, view, frame):
        self.guard()
        op = reply["action"]
        if op == "click":
            x, y = reply["x"], reply["y"]
            fresh = self.capture()
            if (fresh.bounds != frame.bounds or fresh.size != frame.size or
                    fresh.patch(x, y) != frame.patch(x, y)):
                raise Halt("目标像素已变化，已取消点击。")
            px, py = frame.point(x, y)
            self.verify_point(px, py)
            if not self.user.SetCursorPos(px, py):
                raise Halt("无法定位鼠标。")
            self.wait(.12)
            point = wt.POINT()
            if not self.user.GetCursorPos(ct.byref(point)) or (point.x, point.y) != (px, py):
                raise Halt("鼠标位置已变化。")
            self.verify_point(px, py)
            self.send((Input*2)(Input(0, Data(mouse=Mouse(flags=2))), Input(0, Data(mouse=Mouse(flags=4)))))
        elif op == "key":
            vk = KEYS[reply["key"]]
            flag = 0 if vk == 9 else 1
            self.send((Input*2)(Input(1, Data(keyboard=Keyboard(vk=vk, flags=flag))),
                                Input(1, Data(keyboard=Keyboard(vk=vk, flags=flag | 2)))))
        else:
            self.worker(view=view, reply=reply)
        self.wait(.4)


def file_version(path):
    """Read the fixed VS_FIXEDFILEINFO numeric fields without running the application."""
    lib = ct.WinDLL("version.dll")
    size, read, query = lib.GetFileVersionInfoSizeW, lib.GetFileVersionInfoW, lib.VerQueryValueW
    size.argtypes = [wt.LPCWSTR, ct.POINTER(wt.DWORD)]
    size.restype = wt.DWORD
    read.argtypes = [wt.LPCWSTR, wt.DWORD, wt.DWORD, ct.c_void_p]
    read.restype = wt.BOOL
    query.argtypes = [ct.c_void_p, wt.LPCWSTR, ct.POINTER(ct.c_void_p), ct.POINTER(wt.UINT)]
    query.restype = wt.BOOL
    length = size(path, ct.byref(wt.DWORD()))
    if not 0 < length <= 16 * 1024 * 1024:
        return ""
    block = ct.create_string_buffer(length)
    pointer, count = ct.c_void_p(), wt.UINT()
    if not read(path, 0, length, block) or not query(block, "\\", ct.byref(pointer), ct.byref(count)):
        return ""
    if not pointer.value or count.value < 52:
        return ""
    fields = ct.cast(pointer, ct.POINTER(wt.DWORD))
    if fields[0] != 0xFEEF04BD or not (fields[2] or fields[3]):
        return ""
    hi, lo = fields[2], fields[3]
    return f"{hi >> 16}.{hi & 65535}.{lo >> 16}.{lo & 65535}"


def app_identity(target):
    from .desktop_experience import App, digest

    windows = Windows()
    path = windows.process_path(target)
    if not path or windows.bind(target.hwnd) != target:
        raise Halt("无法核对绑定窗口的程序身份。")
    try:
        version = file_version(path)
    except (OSError, AttributeError):
        version = ""
    return App(target.executable, digest(os.path.normcase(os.path.abspath(path))), version)
