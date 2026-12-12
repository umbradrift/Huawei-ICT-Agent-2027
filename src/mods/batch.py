"""One batch operation, any number of routes. No deployment or model calls during resolution."""
from copy import deepcopy
from pathlib import Path

from . import adapt
from .deploy import Deployment, installed, target, current, sha
from .fabric import matches
from .layouts import INDEX, LIMIT, classify, identify, manifest
from .prism import bounded, checked
from .sources import Thunderstore


def discover_external(root, game, managed):
    result = {}
    if game in ("rimworld", "stardew-valley") and target(root, "Mods").is_dir():
        pending = [root / "Mods"]
        limit = 5000
        while pending:
            folder = checked(pending.pop())
            limit -= 1
            if limit < 0:
                raise ValueError("模组目录过多")
            name = "manifest.json" if game == "stardew-valley" else "About/About.xml"
            path = target(folder, name)
            if path.is_file():
                key, version, needs, _ = manifest(bounded(path, 1024**2), game)
                if key in managed and path.relative_to(root).as_posix() in managed[key]["files"]:
                    continue
                if key in result:
                    raise ValueError("已有重复的外部模组：" + key)
                result[key] = dict(version=version, needs=needs)
            elif game == "stardew-valley" or folder == root / "Mods":
                pending.extend(p for p in folder.iterdir() if not p.name.startswith(".") and p.is_dir())
    return result


def is_config(path):
    return path.casefold().startswith("bepinex/config/") or path.casefold().endswith("/config.json")


def requirements(state, external, game, loader_present, previous=()):
    enabled = {key: v for key, v in state.items() if v["enabled"]}
    notes = []
    if enabled and game in INDEX["games"] and not (loader_present or any(v.get("loader") for v in enabled.values())):
        raise ValueError("未检测到 BepInEx，请先安装对应游戏的加载器")
    for key, mod in {**external, **enabled}.items():
        for dep, rule in mod["needs"].items():
            if dep.startswith("ludeon.rimworld") and game == "rimworld":
                notes.append("需核对游戏/DLC：" + dep)
                continue
            other = enabled.get(dep) or external.get(dep)
            if not other:
                if loader_present and "-bepinexpack" in dep:
                    notes.append("已有外部 BepInEx，未确认具体版本：" + rule)
                    continue
                if key in external and dep not in state and dep not in previous:
                    notes.append(f"原有模组 {key} 的前置未确认：{dep}")
                    continue
                raise ValueError(f"{key} 缺少前置 {dep} {rule}")
            if rule != "*" and not matches(other["version"], rule):
                raise ValueError(f"{key} 需要 {dep} {rule}，当前 {other['version']}")
        for note in mod.get("notes", []):
            if note.startswith("incompatibleWith: ") and note.split(": ", 1)[1].casefold() in (enabled | external):
                raise ValueError(f"{key} {note}")
            notes.append(f"{key} · {note}")
    return notes


class Batch:
    def __init__(self, root, storage, game=None, fetch=None):
        self.root = checked(Path(root).absolute())
        self.custom = adapt.recall(storage, self.root) if not game else None
        self.game = "local-" + self.custom["recipe"] if self.custom else identify(self.root, game)
        self.engine = Deployment(self.root, storage, self.game)
        self.source = Thunderstore(self.engine, fetch) if fetch else Thunderstore(self.engine)

    def inventory(self):
        state = self.engine.snapshot()[1]
        external = discover_external(self.root, self.game, state)
        return {"game": self.game, "managed": {k: (v["version"], v["enabled"]) for k, v in state.items()},
                "external": {k: v["version"] for k, v in external.items()}}

    def _loader(self, state):
        return (not any(r.get("loader") for r in state.values()) and
                any(target(self.root, "BepInEx/core/" + f).is_file() for f in ("BepInEx.dll", "BepInEx.Core.dll")))

    def _preview(self, action, start, after, notices):
        old = start[1]
        external = discover_external(self.root, self.game, old)
        if set(external) & set(after):
            raise ValueError("发现同名外部模组，拒绝接管")
        if self.game == "stardew-valley" and after and not target(self.root, "StardewModdingAPI.exe").is_file():
            raise ValueError("需先安装 SMAPI")
        notices.extend(requirements(after, external, self.game, self._loader(old), old))
        # User-owned/generated settings survive removal, updates and profile switches.
        for key, record in after.items():
            for name in list(record["files"]):
                if (is_config(name) and target(self.root, name).exists()
                        and record != old.get(key)):
                    del record["files"][name]
                    notices.append("保留已有配置 " + name)
        return self.engine.prepare(action, start, after, notices, preserve=is_config)

    def install_mods(self, archives=(), packages=(), *, online=False, update=False):
        start = self.engine.snapshot()
        old = start[1]
        after = deepcopy(old)
        if not 1 <= len(archives) + len(packages) <= 64:
            raise ValueError("批次限 1–64 个输入")
        if packages and (not online or self.game not in INDEX["games"]):
            raise ValueError("在线包限已授权的 Thunderstore 游戏")
        remaining = 384 * 1024**2
        incoming, notices, queued = {}, [], {}
        has_loader = self._loader(old)

        def consume(data, name):
            nonlocal remaining
            mods = ([adapt.route(data, self.custom, name, remaining)] if self.custom else
                    classify(data, self.game, name, remaining))
            checksum = sha(data)
            for record in mods:
                remaining -= sum(map(len, record["files"].values()))
                if remaining < 0 or len(incoming) >= 128:
                    raise ValueError("批次超过容量")
                key = record.pop("id")
                record["source_sha256"] = checksum
                if key in incoming:
                    if incoming[key]["source_sha256"] != record["source_sha256"]:
                        raise ValueError("同一批次包含同一模组的不同文件：" + key)
                    continue
                if key in old and old[key]["source_sha256"] != record["source_sha256"] and not update:
                    raise ValueError("已安装其他版本，请明确选择更新：" + key)
                if record.get("loader") and has_loader:
                    raise ValueError("已有外部加载器，不覆盖")
                record["files"] = {k: self.engine.put(v) for k, v in record["files"].items()}
                incoming[key] = after[key] = record
                if self.game in INDEX["games"]:
                    for project, version in record["needs"].items():
                        dep = next(x for x in record["dependencies"] if x.casefold() == project + "-" + version)
                        queue(dep)

        def queue(pin):
            project = pin.rsplit("-", 1)[0].casefold()
            if project in queued and queued[project].casefold() != pin.casefold():
                raise ValueError("前置版本冲突：" + project)
            queued[project] = pin

        for file in archives:
            path = Path(file).absolute()
            if path.suffix.lower() != ".zip":
                raise ValueError("请选择 ZIP 文件")
            consume(bounded(path, LIMIT), path.stem)
        for spec in packages:
            queue(self.source.resolve(spec, self.game))
        processed = set()
        while queued.keys() - processed:
            if len(queued) > 80:
                raise ValueError("依赖数超过上限")
            project = next(k for k in queued if k not in processed)
            pin = queued[project]
            processed.add(project)
            if has_loader and "-bepinexpack" in project:
                notices.append("沿用已有 BepInEx，请核对版本 " + pin)
                continue
            if project in after and after[project].get("pin", "").casefold() == pin.casefold():
                after[project]["enabled"] = True
                for dep in after[project].get("dependencies", []):
                    queue(dep)
                continue
            if not online:
                raise ValueError("缺少前置，请补充 ZIP 或允许联网：" + pin)
            consume(self.source.download(pin), pin)
        return self._preview("update_mods" if update else "install_mods", start, after, notices)

    def change(self, action, ids=()):
        start = self.engine.snapshot()
        after = deepcopy(start[1])
        if action == "restore_vanilla":
            ids = list(after)
        elif action not in ("enable_mods", "disable_mods", "uninstall_mods"):
            raise ValueError("不支持的操作")
        if not ids or set(ids) - after.keys():
            raise ValueError("请选择助手管理的模组")
        ids = set(ids)
        if action == "enable_mods":
            todo = list(ids)
            while todo:
                entry = after[todo.pop()]
                deps = (set(entry["needs"]) & after.keys()) - ids
                if self.game in INDEX["games"]:
                    deps.update(k for k, v in after.items() if v.get("loader") and k not in ids)
                ids.update(deps)
                todo.extend(deps)
        for key in ids:
            if action == "uninstall_mods":
                del after[key]
            else:
                after[key]["enabled"] = action == "enable_mods"
        return self._preview(action, start, after, [])

    def update_all(self):
        state = self.engine.snapshot()[1]
        goals = [v["pin"].rsplit("-", 1)[0] for v in state.values()
                 if v["enabled"] and v.get("pin") and not v.get("loader")]
        if not goals:
            raise ValueError("没有可查询更新的 Thunderstore 普通项目")
        return self.install_mods(packages=goals, online=True, update=True)

    def profile(self, number):
        record = next((p for seq, _, status, p in self.engine.history(1000)
                       if seq == number and status == "applied"), None)
        if not record or record["game"] != self.game:
            raise ValueError("无效历史方案")
        return self._preview("switch_profile", self.engine.snapshot(), record["after"], [])

    def check(self):
        state = self.engine.snapshot()[1]
        changed = [name for name, key in installed(state).items() if current(target(self.root, name)) != key]
        warnings = requirements(state, discover_external(self.root, self.game, state), self.game, self._loader(state))
        return dict(changed=changed, warnings=warnings)

    def repair_missing(self):
        start = self.engine.snapshot()
        return self.engine.prepare("repair_missing", start, start[1], repair=True)

    def apply(self, revision):
        if self.custom:
            adapt.validate(self.root, self.custom)
        else:
            identify(self.root, self.game)
        plan = self.engine.pending.get(revision)
        if plan and plan["action"] not in ("rollback", "repair_missing"):
            # An unchanged file in the approved graph may have been removed since preview.
            changing = {name for name, _, _ in plan["changes"]}
            for name, digest in installed(plan["after"]).items():
                if name not in changing and not is_config(name) and current(target(self.root, name)) != digest:
                    raise ValueError("依赖或已安装文件已变化：" + name)
            old, after = plan["before"], plan["after"]
            external = discover_external(self.root, self.game, old)
            if set(external) & after.keys():
                raise ValueError("预览后出现外部同名包")
            if self.game == "stardew-valley" and after and not target(self.root, "StardewModdingAPI.exe").is_file():
                raise ValueError("SMAPI 状态已变化")
            requirements(after, external, self.game, self._loader(old), old)
        return self.engine.apply(revision)
