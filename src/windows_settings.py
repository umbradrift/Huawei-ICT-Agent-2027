"""Narrow Windows settings adapter. The model never supplies a native API or URI."""
import ctypes as ct
from ctypes import wintypes as wt
import os
from pathlib import Path
from uuid import UUID

from .software_inventory import clean

PAGES = {
    "battery_usage": "batterysaver-usagedetails", "storage": "storagesense",
    "updates": "windowsupdate", "history": "windowsupdate-history",
    "optional": "windowsupdate-optionalupdates", "troubleshoot": "troubleshoot",
    "lid": "powersleep", "sleep": "powersleep", "screen": "powersleep",
    "startup": "startupapps", "browser": "defaultapps", "quiet": "notifications",
    "printer": "printers", "camera": "camera", "mic": "privacy-microphone",
    "mixer": "apps-volume", "advanced_screen": "display-advanced",
    "display": "display", "sound": "sound", "bluetooth": "bluetooth",
}
POWER = {
    "lid": ("4f971e89-eebd-4455-a8de-9e59040e7347", "5ca83367-6e45-459f-a27b-476b1d01c936"),
    "sleep": ("238c9fa8-0aad-41ed-83f4-97be242c8f20", "29f6c1db-86da-48c5-9fdb-f2b67b1f44da"),
    "screen": ("7516b95f-f776-4464-8c53-06167f40cc99", "3c0bc021-c8a8-4e07-a973-6b14cbcb2b7e"),
}


def require_windows():
    if os.name != "nt":
        raise OSError("此操作需要 Windows 桌面。")


def open_page(topic):
    require_windows()
    os.startfile("ms-settings:" + PAGES[topic])


GUID = ct.c_uint32 * 4
PTR = ct.c_void_p


def guid(value):
    return GUID.from_buffer_copy(UUID(value).bytes_le)


def checked(code):
    if code:
        raise ct.WinError(code)


class NativePower:
    def __init__(self):
        require_windows()
        self.api = ct.WinDLL("PowrProf.dll")
        self.free = ct.WinDLL("kernel32.dll").LocalFree
        self.free.argtypes = [PTR]
        self.free.restype = PTR
        for key, signature in {
            "PowerGetActiveScheme": [PTR, ct.POINTER(PTR)],
            "PowerSetActiveScheme": [PTR, PTR],
            "PowerReadACValueIndex": [PTR]*4 + [ct.POINTER(wt.DWORD)],
            "PowerReadDCValueIndex": [PTR]*4 + [ct.POINTER(wt.DWORD)],
            "PowerWriteACValueIndex": [PTR]*4 + [wt.DWORD],
            "PowerWriteDCValueIndex": [PTR]*4 + [wt.DWORD],
        }.items():
            fn = getattr(self.api, key)
            fn.argtypes = signature
            fn.restype = wt.DWORD
        self.api.GetPwrCapabilities.argtypes = [PTR]
        self.api.GetPwrCapabilities.restype = ct.c_ubyte

    def active(self):
        pointer = PTR()
        checked(self.api.PowerGetActiveScheme(None, ct.byref(pointer)))
        if not pointer.value:
            raise OSError("系统未返回活动电源方案。")
        try:
            return str(UUID(bytes_le=ct.string_at(pointer, 16)))
        finally:
            self.free(pointer)

    def has_lid(self):
        # SYSTEM_POWER_CAPABILITIES starts with three BOOLEANs, the third is LidPresent.
        caps = (ct.c_ubyte * 256)()
        return bool(self.api.GetPwrCapabilities(caps) and caps[2])

    def read(self, scheme, supply, key):
        read = {"ac": self.api.PowerReadACValueIndex, "dc": self.api.PowerReadDCValueIndex}[supply]
        group, setting = POWER[key]
        value = wt.DWORD()
        checked(read(None, guid(scheme), guid(group), guid(setting), ct.byref(value)))
        return value.value

    def write(self, scheme, supply, key, value):
        write = {"ac": self.api.PowerWriteACValueIndex, "dc": self.api.PowerWriteDCValueIndex}[supply]
        group, setting = POWER[key]
        checked(write(None, guid(scheme), guid(group), guid(setting), value))

    def activate(self, scheme):
        if self.active() != scheme:
            raise ValueError("活动方案已切换，不能重新激活旧方案。")
        checked(self.api.PowerSetActiveScheme(None, guid(scheme)))


def browsers():
    return associations(("http", "https"))


def associations(subjects):
    import re
    require_windows()
    query = ct.WinDLL("Shlwapi.dll").AssocQueryStringW
    query.argtypes = [wt.DWORD, wt.DWORD, wt.LPCWSTR, wt.LPCWSTR, wt.LPWSTR, ct.POINTER(wt.DWORD)]
    query.restype = ct.c_long
    result = {}
    for subject in subjects:
        protocol = subject in ("http", "https")
        if not protocol and not re.fullmatch(r"\.[a-z0-9]{1,16}", subject):
            raise ValueError("请选择协议或普通扩展名。")
        buf = ct.create_unicode_buffer(1024)
        length = wt.DWORD(len(buf))
        # ASSOCF_IS_PROTOCOL, ASSOCSTR_FRIENDLYAPPNAME
        hr = query(0x1000 if protocol else 0, 4, subject, None, buf, ct.byref(length))
        result[subject] = clean(buf.value) if hr == 0 and buf.value else "未能识别"
    return result


def startup():
    """Read names only. Never follow a shortcut or execute a registered command."""
    require_windows()
    import winreg
    rows, skipped = [], []
    for hive, label, view in ((winreg.HKEY_CURRENT_USER, "当前用户", 0),
                              (winreg.HKEY_LOCAL_MACHINE, "全机 64 位", winreg.KEY_WOW64_64KEY),
                              (winreg.HKEY_LOCAL_MACHINE, "全机 32 位", winreg.KEY_WOW64_32KEY)):
        try:
            with winreg.OpenKey(hive, r"Software\Microsoft\Windows\CurrentVersion\Run",
                                0, winreg.KEY_READ | view) as reg:
                for i in range(winreg.QueryInfoKey(reg)[1]):
                    name = clean(winreg.EnumValue(reg, i)[0])
                    if name:
                        rows.append((name, label + " Run"))
        except FileNotFoundError:
            pass
        except OSError:
            skipped.append(label)
    folder = ct.WinDLL("shell32.dll").SHGetFolderPathW
    folder.argtypes = [PTR, ct.c_int, PTR, wt.DWORD, wt.LPWSTR]
    folder.restype = ct.c_long
    for csidl, label in ((7, "个人启动目录"), (24, "公共启动目录")):
        buf = ct.create_unicode_buffer(260)
        if folder(None, csidl, None, 0, buf) != 0 or not buf.value:
            skipped.append(label)
            continue
        try:
            for path in Path(buf.value).iterdir():
                if path.name.casefold() != "desktop.ini":
                    rows.append((clean(path.name), label))
        except OSError:
            skipped.append(label)
    return sorted(rows, key=lambda x: x[0].casefold()), skipped


def monitors():
    """Virtual desktop rectangles in Windows coordinates, not physical panel sizes."""
    require_windows()
    user = ct.WinDLL("user32.dll", use_last_error=True)
    callback = ct.WINFUNCTYPE(wt.BOOL, PTR, PTR, ct.POINTER(wt.RECT), wt.LPARAM)
    user.EnumDisplayMonitors.argtypes = [PTR, PTR, callback, wt.LPARAM]
    user.EnumDisplayMonitors.restype = wt.BOOL
    rows = []

    @callback
    def visit(handle, hdc, rect, data):
        r = rect.contents
        if r.right > r.left and r.bottom > r.top:
            rows.append((r.left, r.top, r.right, r.bottom))
        return True

    if not user.EnumDisplayMonitors(None, None, visit, 0) or not rows:
        raise OSError("未能读取桌面布局。")
    return sorted(rows)
