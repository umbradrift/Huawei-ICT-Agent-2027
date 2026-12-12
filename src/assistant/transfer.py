"""User-scoped transfers, portable snapshots, data archives and game preferences."""
from contextlib import contextmanager
from hashlib import sha256
from http.client import HTTPSConnection
from io import BytesIO
import ipaddress
import json
from pathlib import Path
import re
import socket
import ssl
from time import monotonic
from urllib.parse import urlsplit
from zipfile import ZipFile, ZIP_DEFLATED

from ..file_agent import DOCUMENT_SUFFIXES
from ..mods.layouts import unpack
from ..software_inventory import inventory
from .catalog import Tool, Output
from .outputs import inputs, publish, LIMIT, safe_name

SAVE = {".sav", ".save", ".dat", ".bin", ".json", ".sl2", ".ess", ".sfs", ".bak",
        ".profile", ".world", ".db", ".xml", ".vdf"}
CONFIG = {".ini", ".cfg", ".json", ".xml", ".toml", ".yaml", ".yml", ".conf"}
DATA = DOCUMENT_SUFFIXES | SAVE | CONFIG | {".webp", ".bmp", ".mp4", ".mp3", ".wav", ".srt", ".log"}


def packed(files):
    buf = BytesIO()
    with ZipFile(buf, "w", ZIP_DEFLATED) as archive:
        for name, data in files.items():
            archive.writestr(safe_name(name), data)
    return buf.getvalue()


def archives(ctx, action):
    if action == "pack":
        files = inputs(ctx, DATA)
        return publish(ctx, {"collection.zip": packed(files)}, "已打包")
    out, remaining = {}, LIMIT
    stack = [(name, data, 0) for name, data in inputs(ctx, {".zip"}, maximum=15).items()]
    while stack:
        ctx.check()
        prefix, data, level = stack.pop()
        for name, content in unpack(data, remaining=remaining).items():
            remaining -= len(content)
            full = safe_name(prefix + "-files/" + name)
            ext = Path(name).suffix.lower()
            if ext == ".zip" and level < 2 and action == "nested":
                stack.append((full, content, level+1))
            elif ext in DATA and full not in out:
                out[full] = content
            else:
                raise ValueError("含不支持的文件类型、嵌套深度或名称冲突。")
            if len(stack)+len(out) > 500:
                raise ValueError("解压项目超过 500 项。")
    return publish(ctx, out, "已解压至新目录")


def snapshot(ctx, kind):
    files = inputs(ctx, SAVE | CONFIG if kind == "save" else DATA)
    manifest = {"version": 1, "kind": kind,
                "sha256": {name: sha256(content).hexdigest() for name, content in files.items()}}
    bundle = {"data/" + name: data for name, data in files.items()}
    bundle["manifest.json"] = json.dumps(manifest, ensure_ascii=False).encode()
    return publish(ctx, {kind + ".zip": packed(bundle)}, "已建立独立版本备份")


def restore(ctx):
    data, = inputs(ctx, {".zip"}, maximum=1).values()
    return publish(ctx, unpack_backup(data), "已按备份清单恢复副本")


def unpack_backup(data):
    bundle = unpack(data, remaining=LIMIT+1024*1024)
    if len(bundle.get("manifest.json", b"")) > 128*1024:
        raise ValueError("备份清单过大。")
    meta = json.loads(bundle.pop("manifest.json"))
    if meta["version"] != 1 or meta["kind"] not in {"save", "backup"}:
        raise ValueError("不支持的备份版本。")
    out = {}
    for key, data in bundle.items():
        name = safe_name(key.removeprefix("data/"))
        if (key != "data/" + name or "/" in name or Path(name).suffix.lower() not in DATA
                or sha256(data).hexdigest() != meta["sha256"][name]):
            raise ValueError("备份内容和清单不符。")
        out[name] = data
    if set(out) != set(meta["sha256"]):
        raise ValueError("备份不完整。")
    return out


def migrate(ctx):
    apps, skipped = inventory()
    data = {"version": 1, "skipped": skipped, "packages": [
        {k: getattr(a, k) for k in ("name", "publisher", "version", "group")} for a in apps]}
    return publish(ctx, {"applications.json": json.dumps(data, ensure_ascii=False, indent=2).encode()},
                   "已导出换机软件清单，未复制程序或账号数据")


def compare_inventory(ctx):
    raw, = inputs(ctx, {".json"}, maximum=1, limit=4*1024**2).values()
    packages = json.loads(raw)["packages"]
    if not isinstance(packages, list) or len(packages) > 10000:
        raise ValueError("无效软件清单。")
    apps, skipped = inventory()
    current = {(a.name, a.publisher): a.version for a in apps}
    absent, different = [], []
    for item in packages:
        name, pub = item["name"], item["publisher"]
        if (name, pub) not in current:
            absent.append(name)
        elif item["version"] != current[name, pub]:
            different.append(name)
    return Output(f"未匹配 {len(absent)} 项，版本不同 {len(different)} 项，本机跳过 {skipped} 处。仅按名称和发布者比较。",
                  "未匹配\n" + "\n".join(absent) + "\n版本不同\n" + "\n".join(different))


def locate_game(ctx, kind):
    from ..disk_space import root_path
    from ..file_insights import scan
    from ..file_agent import _identity
    allowed = SAVE if kind == "saves" else CONFIG
    errors, matches = [], []
    for path, info in scan(root_path(ctx.root), errors):
        ctx.check()
        if path.suffix.casefold() in allowed:
            matches.append((path, _identity(info)))
    matches.sort(key=lambda item: -item[1][3])
    return Output(f"按扩展名找到 {len(matches)} 个候选，显示最近修改的前 60 个。需核对用途。",
                  "\n".join(str(path) for path, _ in matches[:60]) + ("\n有部分目录未查完。" if errors else ""),
                  {"count": len(matches), "partial": bool(errors)}, candidates=tuple(matches[:60]))


def game_config(ctx, key, value):
    (name, raw), = inputs(ctx, {".ini", ".cfg"}, maximum=1, limit=2*1024**2).items()
    if key in ("VSync", "Fullscreen") and value not in (0, 1):
        raise ValueError("布尔选项仅允许 0 或 1。")
    if key == "FrameRateLimit" and not 10 <= value <= 1000:
        raise ValueError("帧上限须为 10 至 1000。")
    if key in ("ResolutionSizeX", "ResolutionSizeY") and not 320 <= value <= 8192:
        raise ValueError("不支持该分辨率数值。")
    pattern = re.compile(rb"(?im)^([ \t]*" + re.escape(key.encode()) + rb"[ \t]*=[ \t]*)([0-9]+)(?=[ \t]*\r?$)")
    if len(pattern.findall(raw)) != 1:
        raise ValueError("设置不存在、非整数或不唯一。")
    edited = pattern.sub(lambda m: m[1]+str(value).encode(), raw)
    if edited == raw:
        return Output("配置已是该值，无需另写副本。")
    return publish(ctx, {"original/" + name: raw, "edited/" + name: edited}, "已生成原始配置与试调副本，尚未应用")


def checked_url(url):
    if not url.isascii() or any(ord(c) < 33 or ord(c) > 126 or c == "\\" for c in url):
        raise ValueError("只支持已编码的 HTTPS 地址。")
    parts = urlsplit(url)
    if (parts.scheme != "https" or parts.username is not None or not parts.hostname
            or parts.port not in (443, None) or parts.fragment or len(url) > 2048):
        raise ValueError("只支持标准 HTTPS 直链。")
    return parts


@contextmanager
def connection(url, headers=None):
    """Connect to the validated numeric address, retaining the original TLS identity."""
    parts = checked_url(url)
    host = parts.hostname
    addresses = socket.getaddrinfo(host, 443, type=socket.SOCK_STREAM)
    for *_, address in addresses:
        ip = ipaddress.ip_address(address[0])
        if not ip.is_global or ip.is_multicast or ip.is_reserved or getattr(ip, "ipv4_mapped", None):
            raise ValueError("仅允许公共地址。")
    conn = HTTPSConnection(host, timeout=12)
    raw = socket.create_connection((addresses[0][4][0], 443), timeout=12)
    try:
        conn.sock = ssl.create_default_context().wrap_socket(raw, server_hostname=host)
        conn.request("GET", (parts.path or "/") + ("?" + parts.query if parts.query else ""),
                     headers=headers or {})
        yield conn.getresponse()
    finally:
        conn.close()
        raw.close()


def fetch(url, ctx):
    with connection(url) as response:
        if response.status != 200:
            raise ValueError("需要直接返回文件的链接，未跟随重定向。")
        data, end = bytearray(), monotonic()+90
        while True:
            ctx.check()
            block = response.read(65536)
            if not block:
                break
            data.extend(block)
            if len(data) > LIMIT or monotonic() > end:
                raise ValueError("达到下载大小或时长上限。")
        if not data or int(response.getheader("Content-Length", str(len(data)))) != len(data):
            raise ValueError("下载长度异常。")
        return bytes(data)


def download(ctx):
    url, expected = ctx.text
    expected = expected.strip().lower()
    if expected and not re.fullmatch("[0-9a-f]{64}", expected):
        raise ValueError("SHA-256 应为 64 位十六进制。")
    content = fetch(url, ctx)
    actual = sha256(content).hexdigest()
    if expected and actual != expected:
        raise ValueError("与用户提供的哈希不一致，未保存。")
    result = publish(ctx, {"payload.download": content}, "已下载到隔离扩展名，未运行" +
                     ("，外部校验值一致" if expected else "，未提供外部校验值"))
    result.local += "\nSHA-256  " + actual
    return result


def register(c):
    c.add(Tool("locate_game", "game", "定位游戏存档或配置", "找存档 查找游戏配置 存档位置",
               "read", "folder", "候选数量，路径仅在本机显示", {"kind": ("saves", "configs")},
               "仅检查选定范围内的文件名和修改时间，需自行核对用途。"), locate_game)
    tools = [
        ("archives", "files", "批量打包解压 ZIP", "嵌套压缩包 zip 压缩文件 解压 打包", "convert",
         {"action": ("pack", "extract", "nested")}, "嵌套最多三层，只处理受支持的数据文件。", archives),
        ("backup", "files", "文件版本备份", "备份文件 备份资料 版本快照", "convert", {},
         "每个版本独立 ZIP 并附校验清单。最多 60 个不同名的数据文件。", lambda ctx: snapshot(ctx, "backup")),
        ("saves", "game", "游戏存档备份", "游戏存档 存档备份 sav", "convert", {},
         "选择已定位的存档或配置文件，可用查找工具先定位。", lambda ctx: snapshot(ctx, "save")),
        ("restore", "files", "从备份恢复副本", "还原存档 恢复备份 恢复文件", "restore", {},
         "仅接受本助手生成的清单 ZIP。校验不能证明文件来源可信。", restore),
        ("migration", "apps", "导出换机软件清单", "迁移软件 换电脑 搬家", "output", {},
         "导出名称、版本、发布者与用途。配置可另行备份。", migrate),
        ("game_config", "game", "生成游戏配置对照副本", "游戏设置 配置文件 帧上限 垂直同步 分辨率 ini cfg",
         "convert", {"key": ("VSync", "Fullscreen", "FrameRateLimit", "ResolutionSizeX", "ResolutionSizeY"),
                     "value": [0, 8192]}, "匹配唯一整数赋值。开关取 0/1、帧上限 10–1000、尺寸 320–8192。", game_config),
    ]
    for key, group, title, tags, source, args, help, fn in tools:
        c.add(Tool(key, group, title, tags, "create", source, "生成新目录，原件保持不变", args, help), fn)
    c.add(Tool("compare_inventory", "apps", "对比换机清单", "软件迁移 缺失软件 版本差异", "read", "files",
               "缺少与版本不同的数量，清单仅本机显示"), compare_inventory)
    c.add(Tool("download", "files", "下载 HTTPS 文件", "下载 校验 sha256", "network", "url",
               "下载副本和哈希", help="用户输入公开直链，可核对 SHA-256。不登录或跟随重定向。"), download)
