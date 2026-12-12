"""Narrow, interactive WinGet adapter. Only a reviewed plan may start a change."""
from dataclasses import dataclass
import json
import os
from pathlib import Path
import re
import subprocess

from .software_inventory import PROTECTED, clean
from .everyday.software import install_location

ACTIONS = {"install": "安装", "upgrade": "更新", "uninstall": "卸载"}
RISKS = {
    "install": "将运行第三方安装程序，可能添加依赖、后台服务或启动项。",
    "upgrade": "更新可能改变兼容性、设置或数据格式，旧版本未必能恢复。",
    "uninstall": "卸载可能移除本地设置、插件和数据。请先备份需要的资料。",
}
ID = r"[A-Za-z0-9][A-Za-z0-9_+-]*(?:\.[A-Za-z0-9_+-]+)+"
VERSION = r"[vV]?[0-9][A-Za-z0-9.+_-]*"
NO_MATCH = 0x8A150014
FALLBACK = "请检查应用安装程序和 WinGet 源，或打开系统的「已安装的应用」。"


class WindowsRunner:
    def executable(self):
        if os.name != "nt" or not os.environ.get("LOCALAPPDATA"):
            raise OSError("软件管理需要 Windows 和 WinGet。")
        exe = Path(os.environ["LOCALAPPDATA"]) / "Microsoft/WindowsApps/winget.exe"
        if not exe.is_absolute() or not exe.exists():
            raise OSError("找不到 WinGet。" + FALLBACK)
        return str(exe)

    def query(self, args):
        out = subprocess.run([self.executable(), *args], shell=False, timeout=60,
                             capture_output=True, stdin=subprocess.DEVNULL,
                             creationflags=subprocess.CREATE_NO_WINDOW)
        return out.returncode, out.stdout.decode("utf-8-sig", "replace")

    def change(self, args):
        return subprocess.run([self.executable(), *args], shell=False,
                              creationflags=subprocess.CREATE_NEW_CONSOLE).returncode


@dataclass(frozen=True)
class Package:
    name: str
    id: str
    version: str
    available: str = ""


@dataclass(frozen=True)
class Plan:
    action: str
    package: Package
    current: str
    target: str
    details: str
    location: str = ""
    parent_id: tuple = ()


def check_id(value):
    if len(value) > 128 or not re.fullmatch(ID, value):
        raise ValueError("请选择完整的 WinGet ID。")
    return ["--id", value, "--exact"]


def table(raw, installed=False, exact=None):
    """Unsupported or truncated exact tables always stop the workflow."""
    parts = re.split(r"(?m)^[ \t]*-{5,}[ \t]*\r?$", raw)
    if len(parts) != 2:
        raise ValueError("无法识别 WinGet 表格。" + FALLBACK)
    rows = []
    suffix = rf"(?:\s+({VERSION}))?(?:\s+winget)?" if installed else r"(?:\s+.*)?"
    for line in parts[1].splitlines():
        if not line.strip() or (installed and re.fullmatch(
                r"(?:\d+ upgrades? available\.?|\d+\s*个可用升级[。.]?)", line.strip(), re.I)):
            continue
        match = re.fullmatch(rf"(.+?)\s+({ID})\s+({VERSION})" + suffix, line.strip())
        if not match or "…" in line or "..." in line or "\ufffd" in line:
            if exact:
                raise ValueError("信息不完整，无法唯一确认软件。" + FALLBACK)
            continue
        name, pkg, version = match.group(1, 2, 3)
        if exact and pkg != exact:
            raise ValueError("软件 ID 不一致，已停止。")
        rows.append(Package(clean(name), pkg, version, (match.group(4) or "") if installed else ""))
    if (exact and len(rows) != 1) or not rows:
        raise ValueError("无法可靠解析软件或存在多个安装实例。" + FALLBACK)
    return rows


class WinGet:
    def __init__(self, log, runner=None):
        self.runner = runner or WindowsRunner()
        self.log = log
        self.pending = None

    def source(self):
        rc, raw = self.runner.query(["source", "export", "winget", "--disable-interactivity"])
        try:
            source = json.loads(raw)
        except ValueError:
            source = None
        if rc or not isinstance(source, dict) or any(source.get(k) != v for k, v in {
            "Name": "winget", "Arg": "https://cdn.winget.microsoft.com/cache",
            "Type": "Microsoft.PreIndexed.Package", "Identifier": "Microsoft.Winget.Source_8wekyb3d8bbwe",
        }.items()):
            raise ValueError("不能确认默认 WinGet 源，已停止。" + FALLBACK)

    def _read(self, command, *args, allow_empty=False):
        code, raw = self.runner.query([command, *args, "--source", "winget", "--disable-interactivity"])
        if allow_empty and (code & 0xffffffff) == NO_MATCH:
            return None
        if code or not raw.strip():
            raise ValueError(f"WinGet 查询未完成（{code & 0xffffffff:#x}）。" + FALLBACK)
        return raw

    def search(self, query):
        if not re.fullmatch(r"[\w][\w .+()-]{0,79}", query):
            raise ValueError("请输入不超过 80 字的公开软件名称。")
        self.source()
        raw = self._read("search", "--query", query, "--count", "20", allow_empty=True)
        return [] if raw is None else table(raw)

    def upgrades(self):
        self.source()
        raw = self._read("list", "--upgrade-available", allow_empty=True)
        return [] if raw is None else [p for p in table(raw, installed=True) if p.available]

    def versions(self, pkg):
        args = check_id(pkg)
        self.source()
        return self._read("show", *args, "--versions")

    def _current(self, pkg):
        raw = self._read("list", *check_id(pkg), allow_empty=True)
        return None if raw is None else table(raw, installed=True, exact=pkg)[0]

    def _inspect(self, action, pkg, version, parent=""):
        args = check_id(pkg)
        if action not in ACTIONS or (version and (action != "install" or len(version) > 80
                                                  or not re.fullmatch(VERSION, version))):
            raise ValueError("操作无效。仅新安装可指定数字开头的版本。")
        self.source()
        current = self._current(pkg)
        if action == "install":
            if current:
                raise ValueError("已安装，请改用更新预览。")
            item = table(self._read("search", *args), exact=pkg)[0]
            target = version or item.version
        else:
            if not current:
                raise ValueError("未找到唯一的已安装软件。")
            item = current
            target = current.available if action == "upgrade" else current.version
            if not target:
                raise ValueError("未发现可用更新。")
        if PROTECTED.search(f"{pkg} {item.name}"):
            raise ValueError("疑似系统、驱动、安全或共享组件，请在系统设置中核对。")
        details = ""
        if action != "uninstall":
            raw = self._read("show", *args, "--version", target)
            header = f"[{pkg}]"
            if header not in raw or not re.search(rf"(?m)[:：]\s*{re.escape(target)}\s*$", raw):
                raise ValueError("软件详情与目标 ID 或版本不符。")
            details = raw[raw.index(header):].strip()
        if parent and action != "install":
            raise ValueError("仅新安装允许指定位置。")
        location, identity = install_location(parent, pkg)
        return Plan(action, item, current.version if current else "", target, details, location, identity)

    def preview(self, action, pkg, version="", *, parent=""):
        self.pending = None
        self.pending = self._inspect(action, pkg, version, parent)
        return self.pending

    def apply(self, plan, *, confirmed=False):
        if confirmed is not True or plan is None or plan is not self.pending:
            raise ValueError("请先核对并确认最新预览。")
        self.pending = None
        label, pkg = ACTIONS[plan.action], plan.package.id
        subject = f"{pkg} {plan.target}"
        try:
            version = plan.target if plan.action == "install" else ""
            if self._inspect(plan.action, pkg, version, os.path.dirname(plan.location)) != plan:
                raise ValueError("软件状态或安装详情已变化，请重新预览。")
        except Exception:
            self.log.audit(label, subject, "复核失败，未执行")
            raise
        args = [plan.action, *check_id(pkg), "--version", plan.target, "--source", "winget", "--interactive"]
        if plan.action == "install":
            args.append("--no-upgrade")
            if plan.location:
                args.extend(["--location", plan.location])
        self.log.audit(label, subject, "已确认，准备启动")
        try:
            rc = self.runner.change(args)
        except Exception:
            self.log.audit(label, subject, "启动或等待失败，请核对系统设置")
            raise
        if rc:
            result = f"取消或失败（{rc & 0xffffffff:#x}），请检查实际状态。"
        else:
            try:
                self.source()
                found = self._current(pkg)
                if plan.action == "uninstall":
                    result = "WinGet 已不再列出该 ID。" if not found else "仍列出该 ID，请检查系统设置。"
                elif found and found.version == plan.target:
                    result = f"WinGet 已确认版本 {plan.target}。"
                else:
                    result = "未确认目标版本，请检查系统设置。"
            except (OSError, ValueError, subprocess.SubprocessError):
                result = "操作已返回，复查失败，请检查系统设置。"
        self.log.audit(label, subject, result)
        return result
