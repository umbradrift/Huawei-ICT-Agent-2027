"""Small Modrinth v2 client. Only API identities and verified CDN artifacts cross this boundary."""
from dataclasses import dataclass
from hashlib import sha512
import json
import re
from typing import Protocol
from urllib.parse import urlencode, urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener

API = "https://api.modrinth.com/v2/"
MAX_FILE = 96 * 1024 * 1024


def identifier(value):
    if not isinstance(value, str) or not re.fullmatch(r"[A-Za-z0-9_-]{1,90}", value):
        raise ValueError("无效的 Modrinth 标识")
    return value


@dataclass(frozen=True)
class Release:
    project: str
    key: str
    number: str
    digest: str
    url: str
    size: int
    # (relation, project, optional exact version ID)
    edges: tuple = ()


class Catalog(Protocol):
    def search(self, text, game, loader): ...
    def versions(self, project, game, loader): ...
    def download(self, release): ...


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args):
        return None


def fetch(url, limit):
    parsed = urlsplit(url)
    if (parsed.scheme != "https" or parsed.netloc not in ("api.modrinth.com", "cdn.modrinth.com")
            or parsed.fragment or "\\" in url):
        raise ValueError("不允许的来源")
    request = Request(url, headers={"User-Agent": "umbradrift/Huawei-ICT-Agent-2027/0.1"})
    with build_opener(NoRedirect()).open(request, timeout=20) as response:
        data = response.read(limit + 1)
    if len(data) > limit:
        raise ValueError("下载超过限制")
    return data


class Modrinth:
    def __init__(self, transport=fetch):
        self.get = transport

    def api(self, path, **params):
        query = "?" + urlencode(params) if params else ""
        return json.loads(self.get(API + path + query, 12 * 1024 * 1024))

    def search(self, text, game, loader):
        if not isinstance(text, str) or not text.strip() or len(text) > 80:
            raise ValueError("搜索词过长或为空")
        facets = [["project_type:mod"], ["versions:" + game], ["categories:" + loader],
                  ["client_side:required", "client_side:optional"]]
        hits = self.api("search", query=text, facets=json.dumps(facets, separators=(",", ":")), limit=10)
        return [{"project": identifier(h["project_id"]), "slug": identifier(h["slug"]),
                 "downloads": int(h["downloads"])} for h in hits["hits"][:10]]

    def versions(self, project, game, loader):
        data = self.api("project/" + identifier(project) + "/version",
                        loaders=json.dumps([loader]), game_versions=json.dumps([game]))
        releases = []
        for v in sorted(data, key=lambda item: item["date_published"], reverse=True):
            if (game not in v["game_versions"] or loader not in v["loaders"]
                    or v["version_type"] != "release" or v.get("status", "listed") != "listed"
                    or v.get("environment") == "server_only"):
                continue
            files = [f for f in v["files"] if f["primary"] and f["filename"].lower().endswith(".jar")]
            if len(files) != 1:
                continue
            f = files[0]
            edges = []
            for dep in v["dependencies"]:
                kind = dep["dependency_type"]
                if kind not in ("required", "incompatible"):
                    continue
                pin = identifier(dep["version_id"]) if dep.get("version_id") else None
                pid = dep.get("project_id")
                if not pid and pin:
                    pid = self.api("version/" + pin)["project_id"]
                edges.append((kind, identifier(pid), pin))
            releases.append(Release(identifier(v["project_id"]), identifier(v["id"]),
                                    v["version_number"][:100], f["hashes"]["sha512"], f["url"],
                                    f["size"], tuple(edges)))
        return releases

    def download(self, release):
        path = urlsplit(release.url)
        if (path.scheme != "https" or path.netloc != "cdn.modrinth.com" or path.query or path.fragment
                or not path.path.startswith(f"/data/{release.project}/versions/")
                or not path.path.lower().endswith(".jar") or not 0 < release.size <= MAX_FILE
                or not re.fullmatch("[0-9a-f]{128}", release.digest)):
            raise ValueError("拒绝未知 CDN、非 JAR 或缺失校验值的文件")
        data = self.get(release.url, release.size)
        if len(data) != release.size or sha512(data).hexdigest() != release.digest:
            raise ValueError("下载长度或 SHA-512 不匹配")
        return data
