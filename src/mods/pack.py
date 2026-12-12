"""Restricted Modrinth client pack exchange. Metadata only, never extract ZIP members."""
from hashlib import sha1, sha512
import io
import json
import re
from zipfile import ZipFile

from .catalog import MAX_FILE, identifier
from .prism import bounded


def dependencies(task):
    return {"minecraft": task.game, "fabric-loader": task.snapshot.runtime["fabricloader"]}


def export_pack(task, destination):
    """Export the selected graph, including already installed exact matches."""
    plan = task.plan
    if (not plan or not plan["versions"] or plan["snapshot"] != task.snapshot.revision
            or destination.suffix.lower() != ".mrpack"):
        raise ValueError("需要有效的 MOD 预览和 .mrpack 文件名")
    files, jars = [], {}
    for r in plan["artifacts"]:
        blob = bounded(task.journal.root / r["digest"], MAX_FILE)
        if sha512(blob).hexdigest() != r["digest"]:
            raise ValueError("缓存已变化")
        path = r["file"]
        if (not re.fullmatch(r"mods/ict-[A-Za-z0-9_-]+-[A-Za-z0-9_-]+\.jar", path)
                or not r["url"].startswith("https://cdn.modrinth.com/data/")):
            raise ValueError("无法导出非标准来源")
        jars[path] = task.adapter.parse(blob)
        files.append(dict(path=path, fileSize=len(blob), downloads=[r["url"]],
                          hashes=dict(sha512=r["digest"], sha1=sha1(blob).hexdigest()),
                          env={"client": "required", "server": "unsupported"}))
    task.adapter.verify(jars, task.snapshot.runtime)
    index = dict(formatVersion=1, game="minecraft", name="ICT Fabric Mods", versionId=plan["revision"][:16],
                 files=files, dependencies=dependencies(task))
    with ZipFile(destination, "x") as archive:
        archive.writestr("modrinth.index.json", json.dumps(index))
    task.log("export", {"count": len(files)})
    return destination


def import_pack(task, path):
    with ZipFile(io.BytesIO(bounded(path, 16 * 1024**2))) as archive:
        if (archive.namelist() != ["modrinth.index.json"]
                or archive.getinfo("modrinth.index.json").file_size > 2 * 1024**2):
            raise ValueError("仅支持不含覆盖文件的纯 MOD 清单，未解压")
        data = json.loads(archive.read("modrinth.index.json"))
    if (data.get("formatVersion") != 1 or data.get("game") != "minecraft"
            or data.get("dependencies") != dependencies(task) or not 1 <= len(data["files"]) <= 12):
        raise ValueError("仅支持同版本、同 Fabric 加载器的 1–12 项客户端清单")
    goals = {}
    for row in data["files"]:
        if (not re.fullmatch(r"mods/[^/:\\]+\.jar", row["path"])
                or row.get("env", {}).get("client", "required") != "required"
                or len(row["downloads"]) != 1):
            raise ValueError("清单包含不支持的文件或可选项")
        url = row["downloads"][0]
        match = re.fullmatch(r"https://cdn\.modrinth\.com/data/([\w-]+)/versions/[^/]+/[^/]+\.jar", url)
        if not match:
            raise ValueError("不接受外部文件来源")
        project = identifier(match[1])
        options = [v for v in task.versions(project) if v.url == url and v.size == row["fileSize"]
                   and v.project == project and v.digest == row["hashes"]["sha512"]]
        if len(options) != 1 or project in goals:
            raise ValueError("清单条目未通过 Modrinth 版本和哈希复核")
        release = options[0]
        task.artifact(release)
        blob = bounded(task.journal.root / release.digest, MAX_FILE)
        if sha1(blob).hexdigest() != row["hashes"]["sha1"]:
            raise ValueError("清单 SHA-1 不匹配")
        goals[project] = release.key
    return task.preview(goals)
