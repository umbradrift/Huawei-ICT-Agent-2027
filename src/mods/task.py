"""Local transaction manager. A model can create a plan, never approve it."""
from contextlib import closing
from hashlib import sha512, sha256
import json
from pathlib import Path
import re
import sqlite3
from uuid import uuid4

from .catalog import Catalog, MAX_FILE, identifier
from .prism import GameAdapter, bounded, checked, digest
from .solver import Conflict, solve


def fingerprint(record):
    return sha256(json.dumps(record, sort_keys=True, ensure_ascii=False).encode()).hexdigest()


def config_patch(adapter, snapshot, item):
    key, field, value = item["file"], item["field"], item["value"]
    if (key not in snapshot.files or not key.startswith("config/") or not key.endswith(".json")
            or not isinstance(field, str) or re.search("token|secret|key|pass|auth|user|address", field, re.I)
            or not re.fullmatch(r"[A-Za-z0-9_.-]{1,80}", field)):
        raise ValueError("仅允许修改已有 JSON 配置项")
    doc = json.loads(bounded(adapter.home / key, 256 * 1024))
    if (not isinstance(doc, dict) or type(value) not in (bool, int, float)
            or type(doc.get(field)) is not type(value)):
        raise ValueError("配置值必须是原类型数值或开关")
    before = doc[field]
    doc[field] = value
    return {**item, "before": before}, json.dumps(doc, indent=2, ensure_ascii=False, allow_nan=False).encode()


class Journal:
    def __init__(self, root):
        self.root = Path(root).absolute()
        self.root.mkdir(parents=True, exist_ok=True, mode=0o700)
        checked(self.root)
        self.db = self.root / "tasks.sqlite3"
        with closing(sqlite3.connect(self.db)) as db:
            db.execute("CREATE TABLE IF NOT EXISTS events (task TEXT, seq INTEGER PRIMARY KEY, "
                       "created TEXT DEFAULT CURRENT_TIMESTAMP, action TEXT, data TEXT)")

    def append(self, task, action, data):
        with closing(sqlite3.connect(self.db)) as db, db:
            db.execute("INSERT INTO events(task,action,data) VALUES (?,?,?)",
                       (task, action, json.dumps(data, ensure_ascii=False)))

    def events(self, task):
        with closing(sqlite3.connect(self.db)) as db:
            return [(kind, json.loads(data)) for kind, data in db.execute(
                "SELECT action,data FROM events WHERE task=? ORDER BY seq", (task,))]

    def tasks(self, root):
        with closing(sqlite3.connect(self.db)) as db:
            rows = db.execute("SELECT task,created,data FROM events WHERE action='start' ORDER BY seq DESC")
            result = []
            for task, date, data in rows:
                if json.loads(data)["root"] == str(root):
                    last = db.execute("SELECT action,data FROM events WHERE task=? AND action IN "
                                      "('publish','preview','rollback','paused') ORDER BY seq DESC LIMIT 1",
                                      (task,)).fetchone()
                    if last:
                        detail = json.loads(last[1])
                        info = detail.get("name") or ", ".join(i["mod"] for i in detail.get("added", []))
                        result.append((task, f"{date} UTC  {task[:8]}  {last[0]}  {info}"))
            return result


class ModTask:
    def __init__(self, adapter: GameAdapter, catalog: Catalog, journal, task_id=None):
        self.adapter, self.catalog, self.journal = adapter, catalog, journal
        if journal.root.is_relative_to(adapter.root):
            raise ValueError("任务缓存不能放进原实例")
        self.snapshot = adapter.inspect()
        self.game = self.snapshot.runtime["minecraft"]
        self.cache = {}
        self.reads = self.transferred = 0
        self.parsed = {}
        self.task = task_id or uuid4().hex
        self.plan = self.published = self.paused = None
        if task_id:
            events = journal.events(task_id)
            if not events or events[0][1]["root"] != str(adapter.root):
                raise ValueError("任务与实例不匹配")
            for action, data in events:
                if action == "preview":
                    self.plan = data
                    self.paused = None
                elif action == "paused":
                    self.paused = data
                elif action == "publishing":
                    pending = adapter.target(data["name"])
                    if pending.exists() and bounded(pending / ".ict-owner", 128) == data["name"].encode():
                        self.published = data["name"]
                elif action == "publish":
                    self.published = data["name"]
                elif action == "rollback":
                    self.published = None
        else:
            self.log("start", {"root": str(adapter.root), "revision": self.snapshot.revision})

    def log(self, action, data):
        self.journal.append(self.task, action, data)

    def versions(self, project):
        project = identifier(project)
        if project not in self.cache:
            if len(self.cache) >= 48:
                raise ValueError("候选项目超出本轮预算")
            self.cache[project] = self.catalog.versions(project, self.game, self.adapter.loader)
        return self.cache[project]

    def artifact(self, release):
        key = release.digest
        if not re.fullmatch("[0-9a-f]{128}", key):
            raise ValueError("无效 SHA-512")
        path = self.journal.root / key
        if key not in self.parsed:
            if not path.exists():
                self.reads += 1
                self.transferred += release.size
                if self.reads > 30 or self.transferred > 384 * 1024**2:
                    raise ValueError("下载预算用尽，请缩小范围")
                data = self.catalog.download(release)
                if sha512(data).hexdigest() != key:
                    raise ValueError("内容校验失败")
                tmp = path.with_name(uuid4().hex)
                with tmp.open("xb") as out:
                    out.write(data)
                tmp.replace(path)
            blob = bounded(path, MAX_FILE)
            if sha512(blob).hexdigest() != key:
                raise ValueError("缓存文件已变化")
            self.parsed[key] = self.adapter.parse(blob)
        return self.parsed[key]

    def preview(self, goals, *, exclude=(), disable=(), changes=(), review_plan=None):
        if self.published:
            raise ValueError("当前已有副本，请先归档或新建任务")
        snap = self.snapshot
        by_id = {v[0]["id"]: k for k, v in snap.jars.items()}
        if (not isinstance(goals, dict) or len(goals) > 12 or len(set(disable)) > 32
                or set(disable) - set(by_id) or len(changes) > 12):
            raise ValueError("目标、禁用列表或配置项无效")
        disabled = sorted({by_id[k] for k in disable})
        patches = [config_patch(self.adapter, snap, item)[0] for item in changes]
        if len({p["file"] for p in patches}) != len(patches):
            raise ValueError("每个配置文件一次只能修改一个字段")
        existing = {k: v for k, v in snap.jars.items() if k not in disabled}
        installed = {snap.files[k] for k in existing}
        occupied = {k.casefold() for k in snap.files if k not in disabled}
        pins = {}
        for slug, pin in goals.items():
            releases = self.versions(slug)
            if not releases:
                raise Conflict(f"{slug} 没有适用的稳定版本")
            project = releases[0].project
            self.cache[project] = releases
            if project in pins:
                raise ValueError("重复目标")
            pins[project] = identifier(pin) if pin is not None else None

        def candidates(project):
            options = self.versions(project)
            return sorted(options, key=lambda r: r.digest not in installed)

        def validate(selected):
            jars = existing.copy()
            artifacts = []
            for project, release in selected.items():
                for kind, dep, pin in release.edges:
                    if kind == "incompatible" and existing and any(
                            r.digest in installed and (not pin or r.key == pin) for r in self.versions(dep)):
                        raise Conflict(f"{project} 与已安装的 {dep} 不兼容")
                name = f"mods/ict-{project}-{release.key}.jar"
                if release.digest not in installed and name.casefold() in occupied:
                    raise Conflict("目标文件已存在：" + name)
                if release.digest in installed:
                    local = next(k for k in existing if snap.files[k] == release.digest)
                    meta = existing[local][0]
                    cached = self.journal.root / release.digest
                    if not cached.exists():
                        blob = bounded(self.adapter.home / local, MAX_FILE)
                        if sha512(blob).hexdigest() != release.digest:
                            raise ValueError("原有文件变化")
                        with cached.open("xb") as out:
                            out.write(blob)
                else:
                    jars[name] = self.artifact(release)
                    meta = jars[name][0]
                artifacts.append(dict(file=name, project=project, version=release.key, number=release.number,
                                  mod=meta["id"], fabric_version=meta["version"], digest=release.digest,
                                  size=release.size, url=release.url, dependency=project not in pins))
            warnings = self.adapter.verify(jars, snap.runtime)
            return artifacts, warnings

        if pins:
            selected, (artifacts, warnings) = solve(pins, candidates, validate, excluded=set(exclude))
        else:
            selected = {}
            artifacts, warnings = validate({})
        added = [a for a in artifacts if a["digest"] not in installed]
        record = dict(artifacts=artifacts, task=self.task, snapshot=snap.revision, runtime=snap.runtime, goals=pins,
                      versions={p: r.key for p, r in selected.items()},
                      edges={p: list(map(list, r.edges)) for p, r in selected.items()},
                      added=added, disabled=disabled, patches=patches, warnings=warnings,
                      bytes=snap.size + sum(a["size"] for a in added) - sum(
                          (self.adapter.home / k).stat().st_size for k in disabled))
        if review_plan:
            denied = review_plan(record)
            if denied:
                return denied
        self.paused = None
        self.plan = {**record, "revision": fingerprint(record)}
        self.log("preview", self.plan)
        return self.plan

    def apply(self, approved_revision):
        plan = self.plan
        if (not plan or self.published or approved_revision != plan["revision"]
                or fingerprint({k: v for k, v in plan.items() if k != "revision"}) != approved_revision
                or self.snapshot.revision != plan["snapshot"]):
            raise ValueError("预览已失效，请重新检查")
        recent = [(k, data) for k, data in self.journal.events(self.task) if k in ("preview", "publish", "rollback")]
        if (not recent or recent[-1][0] == "publish" or
                next((data["revision"] for k, data in reversed(recent) if k == "preview"), None) != approved_revision):
            raise ValueError("此任务已生成副本，请恢复任务后查看")
        additions = {}
        for item in plan["added"]:
            key = item["digest"]
            if not re.fullmatch("[0-9a-f]{128}", key):
                raise ValueError("无效文件标识")
            path = self.journal.root / key
            if digest(path) != key:
                raise ValueError("下载缓存已变化")
            additions[item["file"]] = path, key
        patches = {p["file"]: config_patch(self.adapter, self.snapshot, p)[1] for p in plan["patches"]}
        name = "ICT-Mod-" + uuid4().hex[:16]
        self.log("publishing", {"name": name, "revision": approved_revision})
        path = self.adapter.publish(self.snapshot, additions, plan["disabled"], patches, name)
        self.published = name
        self.log("publish", {"name": name, "revision": approved_revision})
        return path

    def rollback(self, confirmed_name):
        if not self.published or self.published != confirmed_name:
            raise ValueError("请选择本任务副本")
        dest = self.adapter.rollback(confirmed_name)
        self.published = None
        self.log("rollback", {"archive": str(dest)})
        return dest
