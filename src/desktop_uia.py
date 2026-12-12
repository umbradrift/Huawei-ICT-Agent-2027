"""Short-lived UIA client. A blocked accessibility provider cannot hang the desktop host."""
from collections import deque
import ctypes as ct
import json
import os
import sys
from hashlib import sha256

from .desktop_operator import PRIVATE, Halt
from .game_capture import GameWindow
from .software_inventory import clean
from .windows_game_capture import Windows

TYPES = {50000: "Button", 50002: "CheckBox", 50003: "ComboBox", 50004: "Edit",
         50005: "Hyperlink", 50007: "ListItem", 50008: "List", 50011: "MenuItem",
         50013: "RadioButton", 50014: "ScrollBar", 50015: "Slider", 50019: "TabItem",
         50020: "Text", 50023: "Tree", 50024: "TreeItem", 50025: "Custom",
         50028: "DataGrid", 50029: "DataItem", 50030: "Document", 50032: "Window",
         50033: "Pane"}
PATTERNS = {
    "Invoke": (10000, {"Button", "Hyperlink", "MenuItem", "ListItem", "Custom"}),
    "Value": (10002, {"Edit"}),
    "Scroll": (10004, {"List", "Tree", "DataGrid", "Document", "Pane", "Custom"}),
    "ExpandCollapse": (10005, {"MenuItem", "ComboBox", "TreeItem", "Button"}),
    "SelectionItem": (10010, {"TabItem", "ListItem", "TreeItem", "RadioButton", "DataItem"}),
    "Toggle": (10015, {"CheckBox", "Button", "MenuItem", "Custom"}),
}


class Reader:
    def __init__(self, target):
        sys.coinit_flags = 0  # MTA, in this subprocess only
        from comtypes.client import GetModule, CreateObject
        self.lib = GetModule(os.path.join(os.environ["SystemRoot"], "System32", "UIAutomationCore.dll"))
        self.client = CreateObject(self.lib.CUIAutomation, interface=self.lib.IUIAutomation)
        self.walker = self.client.ControlViewWalker
        self.target = target
        self.windows = Windows()
        self.refs = []

    def guard(self):
        state = self.windows.inspect(self.target)
        if not state or not state.foreground or not state.capture_allowed:
            raise Halt("窗口已失焦、关闭或受保护，操作停止。")

    def patterns(self, element, role):
        ops, state = {}, []
        for name, (number, roles) in PATTERNS.items():
            if role not in roles:
                continue
            try:
                unk = element.GetCurrentPattern(number)
            except ct.COMError as exc:
                if exc.hresult & 0xffffffff in (0x80040204, 0x80004002):  # unsupported pattern or interface
                    continue
                raise
            if not unk:
                continue
            ptr = unk.QueryInterface(getattr(self.lib, "IUIAutomation" + name + "Pattern"))
            if name == "Invoke":
                ops["invoke"] = ptr
            elif name == "Value" and not ptr.CurrentIsReadOnly:
                ops["set_text"] = ptr
            elif name == "Scroll" and ptr.CurrentVerticallyScrollable:
                pos = ptr.CurrentVerticalScrollPercent
                state.append(f"滚动 {pos:.1f}%")
                if pos > 0:
                    ops["scroll_up"] = ptr
                if pos < 100:
                    ops["scroll_down"] = ptr
            elif name == "ExpandCollapse":
                value = ptr.CurrentExpandCollapseState
                if value in (0, 1):
                    ops["collapse" if value else "expand"] = ptr
                    state.append("已展开" if value else "已收起")
            elif name == "SelectionItem":
                if ptr.CurrentIsSelected:
                    state.append("已选中")
                else:
                    ops["select"] = ptr
            elif name == "Toggle":
                state.append(("关闭", "开启", "混合")[ptr.CurrentToggleState])
                ops["toggle"] = ptr
        return ops, " ".join(state)

    def scan(self):
        self.guard()
        root = self.client.ElementFromHandle(self.target.hwnd)
        if not root or root.CurrentProcessId != self.target.pid:
            raise Halt("无法识别所选窗口的控件树。")
        result = {"controls": [], "focused": 0, "limited": False, "private": False}
        queue = deque([(root, 0)])
        visited = 0
        while queue:
            element, depth = queue.popleft()
            visited += 1
            if element.CurrentProcessId != self.target.pid:
                result["limited"] = True
                continue
            if element.CurrentIsPassword:
                result["private"] = True
                continue
            role = TYPES.get(element.CurrentControlType, "Other")
            name = "" if role in ("Window", "Document", "Edit") else clean(element.CurrentName, 100)
            if PRIVATE.search(name):
                result["private"] = True
                continue
            if not element.CurrentIsOffscreen and element.CurrentIsEnabled and role not in ("Window", "Other"):
                ops, state = self.patterns(element, role)
                focus = bool(element.CurrentHasKeyboardFocus)
                if ops or name or focus:
                    if len(self.refs) >= 100:
                        result["limited"] = True
                        break
                    rect = element.CurrentBoundingRectangle
                    identity = (tuple(element.GetRuntimeId()), element.CurrentAutomationId,
                                rect.left, rect.top, rect.right, rect.bottom)
                    token = sha256(repr(identity).encode()).hexdigest()
                    result["controls"].append(dict(role=role, name=name, state=state,
                                                   actions=list(ops), token=token,
                                                   feature=sha256((identity[1] or "").encode()).hexdigest()))
                    self.refs.append((element, ops))
                    if focus:
                        result["focused"] = len(self.refs)
            if role == "Edit":
                continue
            child = self.walker.GetFirstChildElement(element)
            while child:
                if depth >= 12 or visited + len(queue) >= 250:
                    result["limited"] = True
                    break
                queue.append((child, depth+1))
                child = self.walker.GetNextSiblingElement(child)
        self.guard()
        return result

    def perform(self, request):
        from .desktop_operator import decision
        view = self.scan()
        if view != request["view"]:
            raise Halt("控件树发生变化，请重新预览。")
        reply = request["reply"]
        op, control = decision(reply, view, None)
        if not control:
            raise Halt("该步骤不是控件操作。")
        element, ops = self.refs[reply["id"]-1]
        pattern = ops[op]
        if element.CurrentIsPassword or not element.CurrentIsEnabled or element.CurrentIsOffscreen:
            raise Halt("该控件已不可操作。")
        self.guard()
        if op == "set_text":
            pattern.SetValue(reply["text"])
        elif op in ("scroll_up", "scroll_down"):
            pattern.Scroll(2, 3 if op == "scroll_down" else 0)  # NoAmount, LargeIncrement/Decrement
        else:
            getattr(pattern, {"invoke": "Invoke", "select": "Select", "toggle": "Toggle",
                              "expand": "Expand", "collapse": "Collapse"}[op])()
        return {"sent": True}


def main():
    try:
        ct.windll.user32.SetProcessDpiAwarenessContext(ct.c_void_p(-4))
        data = json.load(sys.stdin.buffer)
        reader = Reader(GameWindow(**data["window"]))
        output = reader.perform(data) if "reply" in data else reader.scan()
    except ImportError:
        output = {"error": "缺少 Windows 桌面依赖，请安装 requirements-desktop.txt。"}
    except Halt as exc:
        output = {"error": str(exc)}
    except Exception:
        output = {"error": "系统控件不可用或操作未能复核，请手动检查当前窗口。"}
    sys.stdout.buffer.write(json.dumps(output).encode("ascii"))


if __name__ == "__main__":
    main()
