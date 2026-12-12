"""Local help and installation preflight. Search results never become desktop actions."""

import os
import re
import shutil
from pathlib import Path
from urllib.parse import urlsplit

from ..disk_space import root_path
from ..file_agent import _identity
from ..search_audit import AuditedSearch, SearchAuditAgent
from ..software_inventory import inventory

GUIDES = {
    "winword.exe": (
        "Word",
        "support.microsoft.com",
        "样式在「开始」，目录在「引用」，页面方向和纸张在「布局」。",
    ),
    "excel.exe": (
        "Excel",
        "support.microsoft.com",
        "先选完整数据区域，再从「数据」找排序、筛选或删除重复项。",
    ),
    "powerpnt.exe": ("PowerPoint", "support.microsoft.com", "统一版式可从「视图」打开幻灯片母版。"),
    "code.exe": (
        "Visual Studio Code",
        "code.visualstudio.com",
        "用 Ctrl+Shift+P 查找命令，Ctrl+, 打开设置。",
    ),
    "firefox.exe": ("Firefox", "support.mozilla.org", "在右上角应用程序菜单打开设置，用设置搜索框定位选项。"),
    "chrome.exe": ("Chrome", "support.google.com", "右上角菜单 → 设置，搜索目标选项。"),
    "msedge.exe": ("Edge", "support.microsoft.com", "按 Alt+F 打开菜单，进入设置后搜索目标。"),
    "notepad.exe": ("记事本", "support.microsoft.com", "Ctrl+F 查找，Ctrl+H 替换，建议先另存副本。"),
    "explorer.exe": ("文件资源管理器", "support.microsoft.com", "Alt+D 定位地址栏，Ctrl+F 搜索当前目录。"),
}


def guide(exe, goal, controls=()):
    name, domain, hint = GUIDES.get(exe.casefold(), (exe, "", "先读取本机控件，根据可见菜单选择下一步。"))
    target = re.sub(r"\s+", "", goal.casefold())
    ranked = []
    for item in controls:
        label = item["name"].strip()
        if not label or item["role"] == "Edit" or not item["actions"]:
            continue
        word = re.sub(r"\s+", "", label.casefold())
        hits = sum(word[i : i + 2] in target for i in range(len(word) - 1))
        if hits or word in target:
            ranked.append((hits + 5 * (word in target), label))
    result = f"{name} · 常用入口（版本可能不同）\n{hint}"
    if ranked:
        result += "\n本窗口可能相关的控件  " + "、".join(v for _, v in sorted(ranked, reverse=True)[:5])
    return result, " ".join(x for x in [name, "使用帮助", "site:" + domain if domain else ""] if x)


def tutorial(query, search, audit):
    items = AuditedSearch(search, SearchAuditAgent(audit))(query)
    lines = []
    for r in items:
        url = urlsplit(r.source)
        if url.scheme == "https" and url.hostname and url.username is None:
            lines.append(f"{r.title}\n{r.source}\n{r.text[:500]}")
    return "\n\n".join(lines) or "没有可用教程，尝试更精确的软件名和功能名。"


def install_location(parent, package):
    if not parent:
        return "", ()
    base = root_path(parent)
    if not re.fullmatch(r"[A-Za-z0-9_+.-]{2,128}", package) or package.endswith("."):
        raise ValueError("无效安装目录名称。")
    path = base / package
    if os.path.lexists(path) or len(str(path)) > 220:
        raise ValueError("目标已存在或路径过长，请选其他父目录。")
    return str(path), _identity(base.stat())[:2]


def prerequisites(details="", apps=None):
    """Only report clues from local registrations. No inference from unlisted DLLs."""
    if apps is None:
        apps, skipped = inventory()
    else:
        skipped = 0
    lines = [f"安装前检查 · 本机清单有 {len(apps)} 项，跳过 {skipped} 处。"]
    for title, pattern in (
        ("VC++", r"visual c\+\+.*redistributable|vcredist"),
        (".NET 桌面运行库", r"\.net.*desktop.*runtime|windowsdesktop"),
        ("WebView2", r"webview2"),
        ("Java", r"java.*runtime|openjdk|jdk|jre"),
    ):
        matches = [f"{a.name} {a.version}" for a in apps if re.search(pattern, a.name, re.IGNORECASE)]
        clue = "，包详情中有相关字样" if re.search(pattern, details, re.IGNORECASE) else ""
        lines.append(f"{title}{clue}  " + ("、".join(matches[:8]) or "未在清单识别"))
    versions = {}
    for app in apps:
        versions.setdefault(app.name.casefold(), set()).add(app.version)
    multiple = [
        f"{name}  " + " / ".join(sorted(values))
        for name, values in versions.items()
        if len(values) > 1 and re.search("vcredist|visual c\\+\\+|runtime|jdk|webview", name)
    ]
    if multiple:
        lines.append("同名多版本线索，允许正常共存，需按应用要求核对。\n" + "\n".join(multiple[:10]))
    lines.append("未登记不代表缺失。请按发布方要求核对架构和最低版本，不单独下载 DLL。")
    return "\n".join(lines)


def capacity(location):
    if not location:
        return "默认位置由安装程序决定。"
    free = shutil.disk_usage(Path(location).parent).free / 2**30
    return f"请求安装到 {location}，所在卷剩余 {free:.1f} GiB。安装包可能不支持指定位置，需在安装器核实。"


def repair_plan(report):
    """Suggest one focused, independently confirmed trial from the collected evidence."""
    if report is None:
        return "先按症状排查，记录基线。软件异常才考虑重置个人配置，不要改动不熟悉的文件。"
    actions = {
        "disk": "先在磁盘助手检查占用，只暂存已核对的临时文件。复查可用空间，必要时从暂存记录恢复。",
        "device": "先核对异常设备的状态码，在外设管理中检查连接、默认设备和权限。记录旧设备，复查后可切回。",
        "network": "先核对网络连接与登录状态，保留原连接配置。恢复连接后在原范围复测。",
        "web": "在同一网络对照浏览器和受影响应用。恢复原代理或网络选择前先记录当前值。",
        "resource": "先保存工作，在进程排行中定位高负载程序。手动退出一个非必要程序并复测，必要时重新打开。",
        "crash": "先核对崩溃程序及最近更新。若排除运行库问题并怀疑配置损坏，退出软件，选一份个人配置试重置。"
        "重启应用复现原操作，再检查有无新增崩溃。未改善则关闭应用并恢复原配置。",
    }
    flags = {f.key for f in report.findings if f.status == "需核对"}
    return next(
        (text for key, text in actions.items() if key in flags),
        "暂无明确的异常线索，保留现状，先确认错误信息和触发条件。",
    )
