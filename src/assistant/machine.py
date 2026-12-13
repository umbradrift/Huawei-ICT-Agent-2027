"""Fixed host operations. Process names, window titles and user text stay local."""
import ctypes as ct
from ctypes import wintypes as wt
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import time

from .catalog import Tool, Output
from .outputs import output_dir
from .. import diagnostics
from ..desktop_operator import BLOCKED, PRIVATE
from ..disk_space import root_path
from ..file_agent import _checked_path, _identity
from ..file_insights import read_checked, MIB
from ..software_inventory import inventory
from ..windows_game_capture import Windows, MonitorInfo
from ..windows_settings import require_windows


def windows(allowed=None):
    require_windows()
    api = Windows()
    rows = []
    callback = ct.WINFUNCTYPE(wt.BOOL, wt.HWND, wt.LPARAM)
    user = api.user
    user.GetWindowTextW.argtypes = (wt.HWND, wt.LPWSTR, ct.c_int)

    @callback
    def visit(hwnd, _):
        win = api.bind(hwnd)
        if win and allowed is not None and win.executable.casefold() not in allowed:
            return True
        if win and win.pid != os.getpid() and win.executable.casefold() not in BLOCKED:
            title = ct.create_unicode_buffer(180)
            state = api.inspect(win)
            if (state and state.capture_allowed and user.GetWindowTextW(hwnd, title, 180)
                    and not PRIVATE.search(title.value)):
                rows.append((win, title.value))
        return True

    user.EnumWindows.argtypes = (callback, wt.LPARAM)
    if not user.EnumWindows(visit, 0):
        raise OSError("无法列出应用窗口。")
    return rows


def capture_once(selection):
    from ..game_capture import CaptureError, MAX_IMAGE_BYTES
    from ..windows_game_capture import grab
    if selection not in windows():
        raise ValueError("窗口标题或身份已变化，请重新选择。")
    try:
        data = grab("window", selection[0], None)
    except CaptureError as exc:
        raise ValueError("无法截取此窗口，未切换为全屏。") from exc
    if selection not in windows() or not 0 < len(data) <= MAX_IMAGE_BYTES:
        raise ValueError("窗口已变化或图像不可用。")
    return data


def window_id(win):
    # Only store a fingerprint, never a caption, path or reusable handle.
    fields = [win.hwnd,win.pid,win.started,win.executable.casefold()]
    return sha256(json.dumps(fields).encode()).hexdigest()


def window(ctx, action):
    api = Windows()
    target = ctx.window
    state = api.inspect(target)
    if not state or not state.capture_allowed or target.executable.casefold() in BLOCKED:
        raise ValueError("窗口身份或状态变化。")
    hwnd = target.hwnd
    user = api.user
    if action == "focus":
        user.SetForegroundWindow.argtypes = [wt.HWND]
        user.SetForegroundWindow(hwnd)
        if api.foreground() != hwnd:
            raise ValueError("Windows 未允许抢占焦点。")
    else:
        info = MonitorInfo()
        info.size = ct.sizeof(info)
        if not state.display or not user.GetMonitorInfoW(state.display.handle, ct.byref(info)):
            raise OSError("显示器已变化。")
        work = info.work
        middle = (work.right + work.left)//2
        x, right = (work.left, middle) if action == "left" else (middle, work.right)
        user.IsZoomed.argtypes = [wt.HWND]
        user.MoveWindow.argtypes = [wt.HWND, ct.c_int, ct.c_int, ct.c_int, ct.c_int, wt.BOOL]
        user.GetWindowRect.argtypes = [wt.HWND, ct.POINTER(wt.RECT)]
        if user.IsZoomed(hwnd):
            raise ValueError("请先将最大化的窗口还原为普通窗口。")
        rect = wt.RECT()
        if api.bind(hwnd) != target or not user.MoveWindow(hwnd, x, work.top, right-x, work.bottom-work.top, True):
            raise OSError("无法调整窗口。")
        if (not user.GetWindowRect(hwnd, ct.byref(rect)) or
                (rect.left, rect.top, rect.right, rect.bottom) != (x, work.top, right, work.bottom)):
            return Output("窗口实际布局与预期不同，请手动核对。", status="unconfirmed")
    if api.bind(hwnd) != target:
        return Output("窗口状态发生变化，请核对结果。", status="unconfirmed")
    receipt = {} if action=="focus" else {"window":window_id(target),"rect":[x,work.top,right,work.bottom]}
    return Output("已核对目标窗口状态。", target.executable, receipt=receipt)


APPS = {"notepad": "notepad.exe", "calculator": "calc.exe", "paint": "mspaint.exe",
        "explorer": "explorer.exe"}


def launch(ctx, app):
    require_windows()
    folder = Path(os.environ["SystemRoot"])
    path = (folder if app == "explorer" else folder / "System32") / APPS[app]
    if not path.is_absolute() or not path.is_file():
        raise ValueError("系统未安装此程序。")
    proc = subprocess.Popen([str(path)], shell=False, cwd=folder)
    for _ in range(10):
        ctx.check()
        for win, _ in windows():
            if win.pid == proc.pid and win.executable.casefold() == path.name.casefold():
                return Output("已看到本次启动进程的应用窗口。",receipt={"window":window_id(win)})
        time.sleep(.2)
    return Output("已请求启动。应用可能复用旧进程，请在本机核实。", status="unconfirmed")


def packaged(reader):
    rows = reader("apps")
    return sorted({(r["name"], r["id"]) for r in rows
                   if r["name"].isprintable() and 0 < len(r["name"]) <= 160
                   and re.fullmatch(r"[A-Za-z0-9.-]{1,100}_[A-Za-z0-9]{13}![A-Za-z0-9.-]{1,100}", r["id"])})


def open_package(ctx):
    require_windows()
    if ctx.window not in packaged(ctx.reader):
        raise ValueError("应用注册信息已变动。")
    path = Path(os.environ["SystemRoot"]) / "explorer.exe"
    if not path.is_absolute() or not path.is_file():
        raise ValueError("未找到系统资源管理器。")
    ctx.check()
    subprocess.Popen([str(path), "shell:AppsFolder\\" + ctx.window[1]], shell=False, cwd=path.parent)
    return Output("已发出启动请求，请手动确认实际窗口。", ctx.window[0], status="unconfirmed")


def hardware(ctx):
    info, = ctx.reader("hardware")
    cpu, gpu, ram = info["cpu"], info["gpu"], round(info["ram"]/2**30, 1)
    if not cpu or not isinstance(gpu, list) or ram <= 0:
        return Output("未取得有效硬件信息。", status="missing")
    return Output(f"系统报告 CPU {cpu[:120]}，显卡 {'、'.join(gpu)[:300] or '未知'}，内存 {ram} GiB。",
                  metrics={"ram_gib": ram, "gpu_count": len(gpu)})


def processes(ctx, sort):
    import psutil
    rows = []
    for p in psutil.process_iter():
        try:
            p.cpu_percent()
            rows.append(p)
        except psutil.Error:
            continue
    time.sleep(.5)
    ctx.check()
    stats = []
    for p in rows:
        try:
            if p.pid and p.is_running():
                stats.append((p.name(), p.pid, round(p.cpu_percent()/max(1, psutil.cpu_count() or 1), 1),
                              round(p.memory_info().rss/MIB, 1)))
        except psutil.Error:
            continue
    stats.sort(key=lambda item: -item[2 if sort == "cpu" else 3])
    local = "\n".join(f"{name} · PID {pid} · CPU {cpu}% · RSS {rss} MiB" for name, pid, cpu, rss in stats[:15])
    if not stats:
        return Output("无有效进程样本。", status="missing")
    try:
        apps, _ = inventory()
        matches = [a.name for a in apps if len(Path(stats[0][0]).stem) > 3 and
                   Path(stats[0][0]).stem.casefold() in a.name.casefold()]
        if matches:
            local += "\n首项同名软件线索（需核实） " + "、".join(matches[:5])
    except OSError:
        pass
    return Output(f"共采样 {len(stats)} 个进程，首项 CPU {stats[0][2]}%，驻留内存 {stats[0][3]} MiB。"
                  "单次采样不代表持续负载。", local, {"count": len(stats)})


def devices(ctx):
    data = diagnostics.collect(diagnostics.Scope("device"), ctx.reader)
    return Output(data.findings[0].fact, data.render(), status="ok" if data.metrics else "missing")


def network(ctx):
    import psutil
    start = psutil.net_io_counters()
    samples = []
    measured = 0
    for _ in range(3):
        ctx.check()
        begin = time.monotonic()
        result = diagnostics.collect(diagnostics.Scope("network", web=True), ctx.reader, cancel=ctx.cancel)
        measured += int("status" in result.metrics)
        if result.metrics.get("status"):
            samples.append(round((time.monotonic()-begin)*1000))
    end = psutil.net_io_counters()
    ctx.check()
    metrics = {"responded": len(samples), "attempts": measured, "probe_ms": samples}
    try:
        checks = ctx.reader("echo")
        times = [r["ms"] for r in checks if type(r["ms"]) is int and r["ms"] >= 0]
        if len(checks) != 3:
            raise ValueError()
        metrics.update(rtt_ms=times, unanswered=3-len(times))
        detail = f"ICMP 往返时间 {times} ms，未回应 {3-len(times)}/3 次。"
    except (OSError, subprocess.SubprocessError, KeyError, TypeError, ValueError):
        detail = "未取得 ICMP 结果。"
    if not measured and "rtt_ms" not in metrics:
        return Output("探测未能执行，请核对网络权限及系统依赖。", result.render(), status="missing")
    return Output(detail + f"HTTPS 取得 {measured} 次样本，收到 {len(samples)} 次响应。整次探测耗时 {samples} ms，含系统查询和进程开销。"
                  "未响应比例不能代替游戏丢包率。", result.render() +
                  f"\n同期全机接收丢弃计数变化 {end.dropin-start.dropin}，发送 {end.dropout-start.dropout}。", metrics)


def developer(ctx):
    programs = ["python", "pip", "git", "node", "npm", "java", "javac"]
    located = {name: shutil.which(name) for name in programs}
    missing = [k for k, v in located.items() if not v]
    return Output("PATH 未定位到 " + "、".join(missing) if missing else "工具均可定位，未验证版本。",
                  "\n".join(f"{k}  {v or '未找到'}" for k, v in located.items()), {"missing": missing})


def environment(ctx):
    path = output_dir(ctx.destination, ctx.token)
    path.mkdir()
    subprocess.run([sys.executable, "-I", "-m", "venv", "--without-pip", str(path)],
                   cwd=path, stdin=subprocess.DEVNULL, capture_output=True, timeout=60, check=True)
    interpreter = path / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
    if not (path / "pyvenv.cfg").is_file() or not interpreter.is_file():
        raise OSError("虚拟环境不完整。")
    return Output("已建立不含 pip 的独立 Python 环境，未修改全局 PATH。", str(interpreter))


def installer(ctx):
    path, = ctx.inputs
    path = Path(path).absolute()
    parent = root_path(path.parent)
    info = _checked_path(parent, path)
    if path.suffix.lower() not in (".exe", ".msi", ".msix", ".appx", ".download") or not path.is_file():
        raise ValueError("请选择安装包。")
    digest = read_checked(parent, path, info, 512*MIB, digest=True)
    ctx.verify(path, info, digest)
    local = f"{path.name}\nSHA-256  {digest}"
    if os.name == "nt":
        # Fixed script. The literal path is data in a child-only environment variable.
        script = """$ErrorActionPreference='Stop'
[Console]::OutputEncoding=[Text.UTF8Encoding]::new($false)
$s=Get-AuthenticodeSignature -LiteralPath $env:ICT_INSPECT_FILE
$i=(Get-Item -LiteralPath $env:ICT_INSPECT_FILE).VersionInfo
@{status=[string]$s.Status;signer=$s.SignerCertificate.Subject;version=$i.FileVersion} | ConvertTo-Json -Compress"""
        exe = Path(os.environ["SystemRoot"])/"System32/WindowsPowerShell/v1.0/powershell.exe"
        proc = subprocess.run([str(exe), "-NoProfile", "-NonInteractive", "-Command", script],
                              env={**os.environ, "ICT_INSPECT_FILE": str(path)}, check=True, timeout=25,
                              capture_output=True, creationflags=subprocess.CREATE_NO_WINDOW)
        signed = json.loads(proc.stdout.decode("utf-8-sig"))
        local += f"\n签名 {signed['status']}\n发布者 {signed['signer']}\n文件版本 {signed['version']}"
    if _identity(_checked_path(parent, path)) != _identity(info):
        raise ValueError("安装包已变化。")
    return Output("已生成安装包指纹，未运行。需与发行方信息核对。", local)


def clipboard(ctx, action):
    text = ctx.text
    if not text or len(text) > 24000:
        raise ValueError("请先手动导入最多 24000 字的剪贴板文本。")
    lines = text.splitlines()
    formatted = {"trim": lambda: "\n".join(s.strip() for s in lines if s.strip()),
                 "unique": lambda: "\n".join(dict.fromkeys(lines)),
                 "plain": lambda: text, "join": lambda: " ".join(text.split())}[action]()
    return Output(f"处理了 {len(lines)} 行剪贴板文本，仅在本机显示。", formatted)


def notifications(ctx):
    rows = list(dict.fromkeys(x.strip() for x in ctx.text[:24000].splitlines() if x.strip()))
    if not rows:
        raise ValueError("请先粘贴通知。")
    urgent = [s for s in rows if re.search("截止|到期|失败|紧急|逾期|待办|提醒|异常|deadline|failed", s, re.I)]
    return Output(f"去重后 {len(rows)} 条，按关键词标出 {len(urgent)} 条需核对。",
                  "需核对\n" + "\n".join(urgent) + "\n其他\n" + "\n".join(s for s in rows if s not in set(urgent)))


def register(c):
    for k, g, title, tags, mode, source, args, limits, fn in [
        ("package", "apps", "打开已安装的打包应用", "开始菜单 打开软件 商店应用", "launch", "app",
         {}, "由用户选择开始菜单中的包应用，启动前复核注册信息，需手动确认窗口。", open_package),
        ("hardware", "system", "识别处理器、显卡和内存", "硬件型号 cpu gpu 显卡 内存容量", "read", "none",
         {}, "规划摘要包含 CPU、显卡型号和内存容量，不读取设备序列号。", hardware),
        ("window", "apps", "切换或左右排列普通窗口", "窗口管理 切换窗口 左半屏 右半屏 布局", "window", "window",
         {"action": ("focus", "left", "right")}, "每次需重新选择可见普通窗口。", window),
        ("launch", "apps", "打开系统应用", "启动程序 记事本 计算器 资源管理器 画图", "launch", "none",
         {"app": tuple(APPS)}, "仅支持固定应用，不接受路径与命令。", launch),
        ("processes", "system", "后台进程资源排行", "内存占用 cpu占用 谁在占用 后台进程 卡顿", "read", "none",
         {"sort": ("cpu", "memory")}, "进程名仅本机可见，不结束进程。", processes),
        ("devices", "system", "外设异常检查", "打印机 蓝牙 耳机 键盘 麦克风 鼠标 设备", "read", "none",
         {}, "按设备状态码排查，无法确认实体连接。", devices),
        ("network", "system", "网络连接与重复探测", "网络诊断 断网 延迟 dns 丢包", "network", "none",
         {}, "向 www.microsoft.com 各做三次 DNS、HTTPS HEAD 和 ICMP 测试。", network),
        ("developer", "apps", "开发环境自检", "python java node git 开发环境 path", "read", "none",
         {}, "仅检查可发现性。缺少软件可转交软件管理。", developer),
        ("venv", "apps", "创建 Python 虚拟环境", "venv 虚拟环境 python环境", "launch", "output",
         {}, "以当前解释器新建隔离环境，不带 pip。", environment),
        ("installer", "apps", "检查安装包身份", "校验 安装包 签名 发布者 sha256 版本", "read", "files",
         {}, "Windows 读取签名与版本，系统可能联网检查证书。单个文件不超过 512 MiB。", installer),
        ("clipboard", "work", "整理剪贴板文本", "粘贴板 剪贴板 去重 合并行", "read", "clip",
         {"action": ("plain", "unique", "trim", "join")}, "按需导入，历史只保留在当前窗口。", clipboard),
        ("notifications", "work", "汇总粘贴的通知", "通知汇总 消息 提醒 筛选通知", "read", "notifications",
         {}, "每行一条，按关键词标记，无后台监听。", notifications),
    ]:
        c.add(Tool(k, g, title, tags, mode, source, "状态摘要与本机详情", args, limits), fn)
