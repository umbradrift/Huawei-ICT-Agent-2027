"""Fixed public endpoints. No model-provided hosts, free-form download URLs or redirects."""
import json
import os
import re
from urllib.error import HTTPError, URLError
from urllib.parse import urlsplit
from urllib.request import Request, build_opener

from .catalog import NoRedirect
from .layouts import LIMIT, PIN
from .prism import bounded
from .deploy import sha

PROJECT = re.compile(r"([A-Za-z0-9_]{1,80})-([A-Za-z0-9_]{1,100})")
DOMAIN = {"stardew-valley": "stardewvalley", "cyberpunk-2077": "cyberpunk2077",
          "skyrim-se": "skyrimspecialedition", "valheim": "valheim", "rimworld": "rimworld"}


def request(url, maximum, *, token=None):
    part = urlsplit(url)
    if part.scheme != "https" or part.netloc not in ("thunderstore.io", "gcdn.thunderstore.io", "api.nexusmods.com"):
        raise ValueError("不支持的资源来源")
    headers = {"User-Agent": "umbradrift/Huawei-ICT-Agent-2027/0.2"}
    if token:
        if part.netloc != "api.nexusmods.com":
            raise ValueError("凭据不得转发")
        headers.update({"apikey": token, "Application-Name": "ICTModAssistant", "Application-Version": "0.2"})
    try:
        with build_opener(NoRedirect()).open(Request(url, headers=headers), timeout=20) as r:
            data = r.read(maximum + 1)
    except HTTPError as exc:
        raise ValueError(f"{part.netloc} 返回 HTTP {exc.code}，可改用指定版本或本地文件") from None
    except (URLError, OSError):
        raise ValueError("连接 MOD 平台失败") from None
    if len(data) > maximum:
        raise ValueError("下载超过预算")
    return data


def thunder_project(value, game):
    if not isinstance(value, str):
        raise ValueError("无效项目")
    match = re.fullmatch(r"https://thunderstore\.io/c/([\w-]+)/p/(\w+)/(\w+)(?:/([0-9.]+))?/?", value)
    if match:
        community, author, package, version = match.groups()
        if community != game:
            raise ValueError("项目链接属于另一个游戏")
        value = f"{author}-{package}" + ("-" + version if version else "")
    if not (PROJECT.fullmatch(value) or PIN.fullmatch(value)):
        raise ValueError("请填 Thunderstore 作者-项目-版本 或公开项目链接")
    return value


class Thunderstore:
    def __init__(self, cache, fetch=request):
        self.cache = cache
        self.fetch = fetch

    def resolve(self, value, game):
        project = thunder_project(value, game)
        if PIN.fullmatch(project):
            return project
        author, package = project.split("-")
        data = json.loads(self.fetch(f"https://thunderstore.io/api/experimental/package/{author}/{package}/",
                                     2 * 1024**2))
        latest = data["latest"]["full_name"]
        if data.get("is_deprecated") or not PIN.fullmatch(latest) or latest.rsplit("-", 1)[0] != project:
            raise ValueError("无法确认有效公开版本")
        return latest

    def download(self, pin):
        if not PIN.fullmatch(pin):
            raise ValueError("需要已锁定的项目版本")
        path = self.cache.base / ("ts-" + sha(pin.encode()))
        if path.exists():
            return self.cache.read(bounded(path, 64).decode("ascii"))
        data = self.fetch(f"https://gcdn.thunderstore.io/live/repository/packages/{pin}.zip", LIMIT)
        key = self.cache.put(data)
        with path.open("xb") as out:
            out.write(key.encode())
        return data


def external_page(text, game, fetch=request):
    """A page for the user to open. Never send account keys to browsers or models."""
    match = re.fullmatch(r"https://(?:www\.)?nexusmods\.com/([a-z0-9_-]+)/mods/(\d{1,12})(?:/|\?tab=files)?", text)
    if match:
        domain, mod = match.groups()
        if domain != DOMAIN.get(game):
            raise ValueError("Nexus 游戏与选定游戏不符")
        url = f"https://www.nexusmods.com/{domain}/mods/{mod}?tab=files"
        files = []
        token = os.environ.get("ICT_NEXUS_API_KEY")
        if token:
            data = json.loads(fetch(f"https://api.nexusmods.com/v1/games/{domain}/mods/{mod}/files.json",
                                    4 * 1024**2, token=token))
            files = [(int(f["file_id"]), str(f["version"])[:60]) for f in data["files"]
                     if f.get("category_name") == "MAIN"][:20]
        return url, files
    match = re.fullmatch(r"https://steamcommunity\.com/sharedfiles/filedetails/\?id=(\d{1,20})", text)
    if match:
        return text, []
    raise ValueError("仅支持所选游戏的 Nexus 模组页或 Steam 创意工坊详情页")
