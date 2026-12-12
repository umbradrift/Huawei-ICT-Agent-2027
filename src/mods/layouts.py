"""Data-only, bounded archive parsing. All destination roots are host-defined."""
from io import BytesIO
import json
from pathlib import Path
import re
import stat
from xml.etree import ElementTree
from zipfile import BadZipFile, ZipFile

from .deploy import relative, sha, target

INDEX = json.loads(Path(__file__).with_name("r2rules.json").read_text(encoding="utf8"))
GAMES = {k: (v[0], v[1]) for k, v in INDEX["games"].items()}
GAMES.update({
    "stardew-valley": ("星露谷物语 · SMAPI", ["Stardew Valley.exe", "StardewModdingAPI.exe"]),
    "rimworld": ("环世界", ["RimWorldWin64.exe", "RimWorldWin.exe"]),
    "cyberpunk-2077": ("赛博朋克 2077", ["bin/x64/Cyberpunk2077.exe"]),
    "skyrim-se": ("上古卷轴 V 特别版", ["SkyrimSE.exe"]),
})
LOADERS = {
    "lethal-company": ("BepInEx-BepInExPack-5.4.2100", "BepInExPack",
                       "0792b04ac18a70948acfaa2fa9005724809c14538a5a17b765fde2b626f6c710"),
    "valheim": ("denikson-BepInExPack_Valheim-5.4.2202", "BepInExPack_Valheim",
                "d9c3b16992aa6a02069a921a3e4d613240fe291282bb67fe92261b00c6fabf8c"),
}
PIN = re.compile(r"([A-Za-z0-9_]{1,80})-([A-Za-z0-9_]{1,100})-(\d{1,9}\.\d{1,9}\.\d{1,9})")
LIMIT = 128 * 1024**2
NOTES = {"readme.md", "readme.txt", "icon.png", "changelog.md", "license.txt", "license", "manifest.json"}


def identify(root, game=None):
    candidates = [game] if game else GAMES
    hits = [k for k in candidates if k in GAMES and any(target(root, f).is_file() for f in GAMES[k][1])]
    if len(hits) != 1:
        raise ValueError("无法唯一识别客户端，请选择对应游戏和含主程序的目录")
    return hits[0]


def unpack(data, remaining=256 * 1024**2):
    if len(data) > LIMIT:
        raise ValueError("单包超过 128 MiB")
    files, seen = {}, set()
    try:
        with ZipFile(BytesIO(data)) as archive:
            if len(archive.infolist()) > 5000:
                raise ValueError("压缩包条目过多")
            for entry in archive.infolist():
                path = relative(entry.orig_filename.removesuffix("/"))
                mode = stat.S_IFMT(entry.external_attr >> 16)
                if (mode not in (0, stat.S_IFREG, stat.S_IFDIR) or entry.flag_bits & 1
                        or path.casefold() in seen):
                    raise ValueError("拒绝链接、加密或重名文件")
                seen.add(path.casefold())
                if entry.is_dir():
                    continue
                if entry.file_size > min(remaining, LIMIT):
                    raise ValueError("解压大小超过预算")
                remaining -= entry.file_size
                if path.lower().endswith((".exe", ".lnk", ".url", ".ps1", ".bat", ".cmd", ".vbs", ".msi", ".scr")):
                    raise ValueError("压缩包包含需单独审查的程序或脚本")
                files[path] = archive.read(entry)
    except BadZipFile as exc:
        raise ValueError("仅接受有效 ZIP 包") from exc
    if not files:
        raise ValueError("空包")
    return files


def read_json(data):
    if len(data) > 1024**2:
        raise ValueError("清单过大")
    return json.loads(data.decode("utf-8-sig"))


def identity(key):
    if not isinstance(key, str) or not re.fullmatch(r"[a-zA-Z0-9_][a-zA-Z0-9_.-]{0,139}", key):
        raise ValueError("无效的模组 ID")
    return relative(key).casefold()


def archive_id(name):
    if re.fullmatch("[a-zA-Z0-9_][a-zA-Z0-9_.-]{0,139}", name):
        return identity(name)
    return "local-" + sha(name.encode())[:20]


def item(key, version, files, needs=None, notes=(), **extra):
    if not files or len(str(version)) > 100 or not str(version).isprintable():
        raise ValueError("无法识别文件或版本")
    return dict(id=identity(key), version=str(version), files=files, needs=needs or {},
                notes=list(notes), enabled=True, **extra)


def manifest(data, game):
    if game == "stardew-valley":
        obj = {k.casefold(): v for k, v in read_json(data).items()}
        needs = {}
        for dep in obj.get("dependencies", []):
            d = {k.casefold(): v for k, v in dep.items()}
            if d.get("isrequired", True):
                needs[identity(d["uniqueid"])] = ">=" + d["minimumversion"] if d.get("minimumversion") else "*"
        if obj.get("contentpackfor"):
            pack = {k.casefold(): v for k, v in obj["contentpackfor"].items()}
            needs[identity(pack["uniqueid"])] = ">=" + pack["minimumversion"] if pack.get("minimumversion") else "*"
        notes = ["需核对 SMAPI 版本 ≥ " + str(obj["minimumapiversion"])] if obj.get("minimumapiversion") else []
        if obj.get("minimumgameversion"):
            notes.append("需核对游戏版本 ≥ " + str(obj["minimumgameversion"]))
        return identity(obj["uniqueid"]), obj["version"], needs, notes
    if len(data) > 1024**2 or "<!" in data.decode("utf-8-sig").replace("<!--", ""):
        raise ValueError("拒绝非标准 XML 清单")
    xml = ElementTree.fromstring(data.decode("utf-8-sig"))
    needs = {identity(el.text): "*" for el in xml.findall("./modDependencies/li/packageId")}
    notes = [f"{k}: {el.text}" for k in ("loadAfter", "loadBefore", "incompatibleWith", "supportedVersions")
             for el in xml.findall(f"./{k}/li")]
    return identity(xml.findtext("packageId")), xml.findtext("modVersion") or "unknown", needs, notes


def folders(files, game):
    suffix = "manifest.json" if game == "stardew-valley" else "about/about.xml"
    roots = [(p[:-len(suffix)], p) for p in files if p.lower() == suffix or p.lower().endswith("/" + suffix)]
    if not roots:
        raise ValueError("没有找到 " + suffix)
    result, claimed = [], set()
    for prefix, path in roots:
        key, version, needs, notes = manifest(files[path], game)
        routed = {}
        for name, blob in files.items():
            if name.startswith(prefix):
                if name in claimed:
                    raise ValueError("存在嵌套模组，需手动确认")
                claimed.add(name)
                routed["Mods/" + key + "/" + name[len(prefix):]] = blob
        result.append(item(key, version, routed, needs, notes))
    if any(p not in claimed and p.split("/")[-1].lower() not in NOTES for p in files):
        raise ValueError("压缩包有未识别的额外文件")
    return result


def thunder(files, game, pin, checksum):
    if not pin or not PIN.fullmatch(pin):
        raise ValueError("本地 Thunderstore 文件名须为 作者-项目-版本.zip")
    owner, name, version = PIN.fullmatch(pin).groups()
    if "manifest.json" not in files:
        raise ValueError("缺少包根目录的 manifest.json")
    obj = read_json(files["manifest.json"])
    if (obj["name"], obj["version_number"]) != (name, version):
        raise ValueError("清单与请求不符")
    key = owner + "-" + name
    needs = {}
    if not isinstance(obj["dependencies"], list) or len(obj["dependencies"]) > 80:
        raise ValueError("依赖列表过长或格式无效")
    for dep in obj["dependencies"]:
        if not isinstance(dep, str) or not PIN.fullmatch(dep):
            raise ValueError("前置标识无效")
        project, number = dep.rsplit("-", 1)
        if project.casefold() in needs and needs[project.casefold()] != number:
            raise ValueError("存在重复的前置版本要求")
        needs[project.casefold()] = number
    cfg = INDEX["games"][game]
    rules = INDEX["rules"][cfg[2]]
    routes = {alias.lower(): r for r in rules for alias in (r[0], r[0].removeprefix("BepInEx/"))}
    ext = sorted(((x, r) for r in rules for x in r[1]), key=lambda row: -len(row[0]))
    routed = {}
    loader = LOADERS.get(game)
    if loader and pin == loader[0] and checksum != loader[2]:
        raise ValueError("框架 SHA-256 与已核对版本不符")
    if loader and pin == loader[0] and checksum == loader[2]:
        for path, blob in files.items():
            file = path.removeprefix(loader[1] + "/")
            if file != path and (file in ("doorstop_config.ini", "winhttp.dll") or file.startswith("BepInEx/")):
                routed[file] = blob
        return item(key, version, routed, needs, ["首次部署加载器，含本机代码。请单独核准。"], loader=True, pin=pin)
    for path, blob in files.items():
        if path.lower() in NOTES or path in cfg[3]:
            continue
        match = next((alias for alias in routes if path.lower().startswith(alias + "/")), None)
        if match:
            rule, tail = routes[match], path[len(match) + 1:]
        else:
            rule = next((r for suffix, r in ext if path.lower().endswith(suffix)), None)
            if not rule or "/" in path:
                raise ValueError("无法安全确定安装目录：" + path)
            tail = path
        route, _, method, _ = rule
        if route == "BepInEx/core":
            raise ValueError("普通插件不能替换框架核心")
        dest = route + "/" + (key + "/" if method == "subdir" else "") + tail
        if dest in routed:
            raise ValueError("部署路径重叠")
        routed[dest] = blob
    return item(key, version, routed, needs, pin=pin, dependencies=obj["dependencies"])


def assets(files, game, key):
    routed = {}
    skyrim = game == "skyrim-se"
    for path, data in files.items():
        low = path.lower()
        if low.split("/")[-1] in NOTES:
            continue
        if "fomod/" in low:
            raise ValueError("含 FOMOD 可选项，请交给 Vortex 或 MO2 选择安装分支")
        if skyrim:
            resource = re.search(r"(?:^|/)((?:textures|meshes|sound|interface)/.+)$", low)
            if resource and low.endswith((".dds", ".nif", ".wav", ".xwm", ".swf")):
                dest = "Data/" + path[resource.start(1):]
            elif low.endswith((".esp", ".esl", ".esm", ".bsa")) and "/" not in low.removeprefix("data/"):
                dest = "Data/" + path.split("/")[-1]
            else:
                raise ValueError("复杂 Skyrim 结构，请用 Vortex 或 MO2")
        else:
            if "info.json" in low or "mods/" in low:
                raise ValueError("REDmod 需要独立部署，请使用专用管理器")
            route = next((r for suffix, r in [((".archive", ".xl"), "archive/pc/mod"),
                                             ((".reds",), "r6/scripts"), ((".tweak", ".yaml"), "r6/tweaks")]
                          if low.endswith(suffix)), None)
            if not route:
                raise ValueError("未识别的 2077 资源：" + path)
            anchor = re.search(r"(?:^|/)" + route + "/", low)
            if not anchor and "/" in path:
                raise ValueError("无法确认资源子目录")
            dest = route + "/" + (path[anchor.end():] if anchor else path)
        if dest in routed:
            raise ValueError("同名资源冲突")
        routed[dest] = data
    note = "插件请在管理器中启用并用 LOOT 核对排序" if skyrim else "仍需确认脚本及扩展框架前置"
    return item(archive_id(key), "local", routed, notes=[note])


def classify(data, game, name, remaining):
    files = unpack(data, remaining)
    if game in INDEX["games"]:
        return [thunder(files, game, name, sha(data))]
    if game in ("stardew-valley", "rimworld"):
        return folders(files, game)
    if game in ("skyrim-se", "cyberpunk-2077"):
        return [assets(files, game, name)]
    raise ValueError("未知布局，仅允许分析")
