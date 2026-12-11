"""Native Windows adapters. Capture runs in a bounded, one-shot subprocess."""
from dataclasses import asdict
import ctypes as ct
from ctypes import wintypes as wt
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import time

from .game_capture import CaptureError, Display, GameWindow, MAX_IMAGE_BYTES, WindowState


class MonitorInfo(ct.Structure):
    _fields_ = [
        ("size", wt.DWORD), ("monitor", wt.RECT), ("work", wt.RECT),
        ("flags", wt.DWORD), ("device", wt.WCHAR * 32),
    ]


class Windows:
    def __init__(self):
        self.user = ct.WinDLL("user32", use_last_error=True)
        self.dwm = ct.WinDLL("dwmapi")
        for dll, name, result, arguments in [
            (self.user, "GetForegroundWindow", wt.HWND, []),
            (self.user, "GetWindowThreadProcessId", wt.DWORD, [wt.HWND, ct.POINTER(wt.DWORD)]),
            (self.user, "IsWindowVisible", wt.BOOL, [wt.HWND]),
            (self.user, "IsIconic", wt.BOOL, [wt.HWND]),
            (self.user, "MonitorFromWindow", wt.HMONITOR, [wt.HWND, wt.DWORD]),
            (self.user, "GetMonitorInfoW", wt.BOOL, [wt.HMONITOR, ct.POINTER(MonitorInfo)]),
            (self.user, "GetWindowDisplayAffinity", wt.BOOL, [wt.HWND, ct.POINTER(wt.DWORD)]),
            (self.dwm, "DwmGetWindowAttribute", wt.LONG, [wt.HWND, wt.DWORD, ct.c_void_p, wt.DWORD]),
        ]:
            function = getattr(dll, name)
            function.restype = result
            function.argtypes = arguments

    def foreground(self):
        return self.user.GetForegroundWindow()

    @staticmethod
    def process_path(target):
        import psutil

        try:
            process = psutil.Process(target.pid)
            return process.exe() if process.create_time() == target.started else ""
        except psutil.Error:
            return ""

    def bind(self, hwnd):
        import psutil

        if not hwnd or not self.user.IsWindowVisible(hwnd) or self.user.IsIconic(hwnd):
            return None
        pid = wt.DWORD()
        if not self.user.GetWindowThreadProcessId(hwnd, ct.byref(pid)) or not pid.value:
            return None
        try:
            process = psutil.Process(pid.value)
            target = GameWindow(hwnd, pid.value, process.create_time(), process.name())
        except psutil.Error:
            return None
        current_pid = wt.DWORD()
        self.user.GetWindowThreadProcessId(hwnd, ct.byref(current_pid))
        return target if current_pid.value == target.pid else None

    def inspect(self, target):
        if self.bind(target.hwnd) != target:
            return None
        cloaked = wt.DWORD()
        self.dwm.DwmGetWindowAttribute(target.hwnd, 14, ct.byref(cloaked), ct.sizeof(cloaked))
        if cloaked.value:
            return None
        affinity = wt.DWORD()
        restricted = self.user.GetWindowDisplayAffinity(target.hwnd, ct.byref(affinity)) and affinity.value
        monitor = self.user.MonitorFromWindow(target.hwnd, 0)  # MONITOR_DEFAULTTONULL
        info = MonitorInfo()
        info.size = ct.sizeof(info)
        display = None
        if monitor and self.user.GetMonitorInfoW(monitor, ct.byref(info)):
            rect = info.monitor
            display = Display(monitor, info.device, (rect.left, rect.top, rect.right, rect.bottom))
        return WindowState(display, self.foreground() == target.hwnd, not restricted)


def grab(source, window, display):
    if sys.platform != "win32":
        raise CaptureError("需要 Windows 桌面会话。")
    with TemporaryDirectory(prefix="ict-capture-") as directory:
        image = Path(directory) / "capture.png"
        payload = json.dumps([source, asdict(window), asdict(display) if display else None])
        try:
            process = subprocess.run(
                [sys.executable, "-m", "src.windows_game_capture", payload, str(image)],
                cwd=Path(__file__).resolve().parents[1], capture_output=True,
                timeout=6, creationflags=subprocess.CREATE_NO_WINDOW,
            )
        except subprocess.TimeoutExpired as error:
            raise CaptureError("窗口等待新帧超时。" if source == "window" else "显示器等待新帧超时。",
                               fallback_allowed=source == "window") from error
        if process.returncode:
            reason = process.stderr.decode("utf-8", "replace").strip().splitlines()
            raise CaptureError(reason[-1] if reason else "捕获后端无法取得截图。",
                               fallback_allowed=process.returncode == 2)
        with image.open("rb") as file:
            return file.read(MAX_IMAGE_BYTES + 1)


def _window_frame(hwnd, image):
    from PIL import Image
    from windows_capture import WindowsCapture

    capture = WindowsCapture(window_hwnd=hwnd, cursor_capture=False)
    captured = False

    @capture.event
    def on_frame_arrived(frame, control):
        nonlocal captured
        try:
            pixels = frame.frame_buffer
            Image.fromarray(pixels[:, :, [2, 1, 0]]).save(image, "PNG")
            captured = True
        finally:
            control.stop()

    @capture.event
    def on_closed():
        pass

    capture.start()
    if not captured:
        raise CaptureError("窗口捕获没有返回新帧。", fallback_allowed=True)


def _display_index(outputs, display):
    matches = [
        (device_index, output_index)
        for device_index, device_outputs in enumerate(outputs)
        for output_index, output in enumerate(device_outputs)
        if output.attached_to_desktop and output.hmonitor == display.handle
        and output.devicename.casefold() == display.name.casefold()
    ]
    if len(matches) != 1:
        raise CaptureError("无法唯一匹配游戏所在的显示器。")
    return matches[0]


def _display_frame(window, display, image, check):
    import dxcam
    from PIL import Image

    # DXcam v0.3.0 does not expose monitor handles in its public output_info().
    # Use the pinned wheel's output descriptors instead of guessing by index.
    device, output = _display_index(vars(dxcam)["__factory"].outputs, display)
    camera = dxcam.create(device_idx=device, output_idx=output, output_color="BGRA", backend="dxgi")
    try:
        deadline = time.monotonic() + 2
        while time.monotonic() < deadline:
            check(window, display)
            pixels = camera.grab(new_frame_only=True)
            check(window, display)
            if pixels is not None:
                Image.fromarray(pixels[:, :, [2, 1, 0]]).save(image, "PNG")
                return
            time.sleep(0.025)
        raise CaptureError("显示器没有返回新帧。")
    finally:
        camera.release()


def _capture(source, window, display, image):
    windows = Windows()

    def check(target, expected_display=None):
        state = windows.inspect(target)
        if state is None or not state.capture_allowed:
            raise CaptureError("目标窗口已关闭、最小化或限制捕获。")
        if expected_display and (not state.foreground or state.display != expected_display):
            raise CaptureError("游戏已离开前台或显示器发生变化。")

    check(window, display)
    if source == "window":
        _window_frame(window.hwnd, image)
    else:
        _display_frame(window, display, image, check)
    check(window, display)


if __name__ == "__main__":
    try:
        source, window_data, display_data = json.loads(sys.argv[1])
        if display_data:
            display_data["bounds"] = tuple(display_data["bounds"])
        _capture(source, GameWindow(**window_data),
                 Display(**display_data) if display_data else None, Path(sys.argv[2]))
    except CaptureError as error:
        print(error, file=sys.stderr)
        raise SystemExit(2 if error.fallback_allowed else 3) from error
    except ImportError:
        print("缺少 Windows 截图依赖，请安装 requirements-desktop.txt。", file=sys.stderr)
        raise SystemExit(3)
    except Exception as error:
        # Native permission/driver errors are surfaced without widening capture scope.
        print(f"截图后端报错：{error}", file=sys.stderr)
        raise SystemExit(3) from None
