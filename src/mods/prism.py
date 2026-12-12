"""Create new, named Prism instances. Never edit the selected instance or copy saves."""
from dataclasses import dataclass
from hashlib import sha512, sha256
import json
from pathlib import Path
import re
import shutil
import stat
from typing import Protocol
from uuid import uuid4

from .catalog import MAX_FILE
from .fabric import read_jar, validate


def checked(path):
    for part in (*reversed(path.parents), path):
        info = part.lstat()
        if stat.S_ISLNK(info.st_mode) or getattr(info, "st_file_attributes", 0) & 0x400:
            raise ValueError("不支持链接或重解析点")
    if not (stat.S_ISDIR(info.st_mode) or stat.S_ISREG(info.st_mode)):
        raise ValueError("不支持特殊文件")
    return path


def bounded(path, maximum):
    with checked(path).open("rb") as stream:
        data = stream.read(maximum + 1)
    if len(data) > maximum:
        raise ValueError("文件过大")
    return data


def digest(path):
    with checked(path).open("rb") as stream:
        return sha512_stream(stream)


def sha512_stream(stream):
    value = sha512()
    for block in iter(lambda: stream.read(1024 * 1024), b""):
        value.update(block)
    return value.hexdigest()


@dataclass
class Snapshot:
    runtime: dict
    files: dict
    jars: dict
    revision: str
    size: int


class GameAdapter(Protocol):
    root: Path
    home: Path
    loader: str

    def parse(self, blob): ...
    def target(self, name): ...
    def inspect(self) -> Snapshot: ...
    def verify(self, jars, runtime): ...
    def publish(self, snapshot, additions, disabled, patches, name): ...
    def rollback(self, name): ...


def instances(root):
    return [p.name for p in checked(Path(root).absolute()).iterdir()
            if p.is_dir() and (p / "mmc-pack.json").is_file()]


def instance_name(name):
    if not re.fullmatch(r"ICT-Mod-[a-f0-9]{16}", name):
        raise ValueError("不是助手创建的实例编号")
    return name


class Prism:
    loader = "fabric"
    verify = staticmethod(validate)
    parse = staticmethod(read_jar)

    def __init__(self, root):
        self.root = checked(Path(root).absolute())
        if ".." in self.root.parts:
            raise ValueError("无效实例路径")
        candidates = [p for p in (self.root / ".minecraft", self.root / "minecraft") if p.is_dir()]
        if len(candidates) != 1:
            raise ValueError("请选择包含 mmc-pack.json 和唯一游戏目录的 Prism 实例")
        self.home = checked(candidates[0])

    def inspect(self):
        pack = bounded(self.root / "mmc-pack.json", 1024 * 1024)
        parts = json.loads(pack)["components"]
        components = {p["uid"]: p.get("version") for p in parts}
        if (len(parts) != len(components) or "net.fabricmc.fabric-loader" not in components
                or set(components) - {"net.minecraft", "net.fabricmc.fabric-loader",
                                      "org.lwjgl3", "org.lwjgl", "net.fabricmc.intermediary"}
                or (self.root / "patches").exists()):
            raise ValueError("仅支持标准 Minecraft Java + Fabric 实例，暂不复制自定义组件")
        runtime = {"minecraft": components["net.minecraft"], "fabricloader": components["net.fabricmc.fabric-loader"]}
        if not all(isinstance(v, str) and re.fullmatch(r"[0-9]+(?:\.[0-9]+){1,4}", v)
                   for v in runtime.values()):
            raise ValueError("无法确定游戏或 Fabric 版本")
        files, jars = {}, {}
        size = 0
        for folder in ("mods", "config", "options.txt", "resourcepacks", "shaderpacks"):
            todo = [self.home / folder]
            if not todo[0].exists() and not todo[0].is_symlink():
                continue
            while todo:
                item = checked(todo.pop())
                if item.is_dir():
                    todo.extend(item.iterdir())
                    continue
                key = item.relative_to(self.home).as_posix()
                size += item.stat().st_size
                if len(files) >= 30000 or size > 12 * 1024**3:
                    raise ValueError("实例超出副本预算")
                files[key] = digest(item)
                if folder == "mods" and item.suffix.lower() == ".jar":
                    if item.parent != self.home / "mods" or item.name.startswith("."):
                        raise ValueError("发现非标准模组布局，无法确认启用范围")
                    jars[key] = read_jar(bounded(item, MAX_FILE))
        rev = sha256(pack + json.dumps(files, sort_keys=True).encode()).hexdigest()
        return Snapshot(runtime, files, jars, rev, size)

    def target(self, name):
        return checked(self.root.parent) / instance_name(name)

    def publish(self, snapshot, additions, disabled, patches, name):
        """Build outside the visible instance name and expose only a complete, verified tree."""
        target = self.target(name)
        if target.exists() or self.inspect().revision != snapshot.revision:
            raise ValueError("目标已存在或原实例已变化，请重新生成方案")
        temp = target.parent / (".ict-" + uuid4().hex)
        temp.mkdir(mode=0o700)
        try:
            home = temp / self.home.name
            (home / "mods").mkdir(parents=True)
            pack = bounded(self.root / "mmc-pack.json", 1024 * 1024)
            (temp / "mmc-pack.json").write_bytes(pack)
            (temp / "instance.cfg").write_text(f"[General]\nInstanceType=OneSix\nname={name}\n", encoding="utf8")
            expected = {}
            for key, hash_value in snapshot.files.items():
                if key in disabled:
                    continue
                dest = home / key
                dest.parent.mkdir(parents=True, exist_ok=True)
                with dest.open("xb") as out:
                    if key in patches:
                        out.write(patches[key])
                        hash_value = sha512(patches[key]).hexdigest()
                    else:
                        with checked(self.home / key).open("rb") as source:
                            shutil.copyfileobj(source, out)
                expected[key] = hash_value
            for key, (source, hash_value) in additions.items():
                if not re.fullmatch(r"mods/ict-[A-Za-z0-9_-]+-[A-Za-z0-9_-]+\.jar", key):
                    raise ValueError("非法目标文件名")
                with checked(source).open("rb") as inp, (home / key).open("xb") as out:
                    shutil.copyfileobj(inp, out)
                expected[key] = hash_value
            copy = Prism(temp).inspect()
            if (copy.files != expected or copy.runtime != snapshot.runtime
                    or self.inspect().revision != snapshot.revision or target.exists()):
                raise ValueError("文件校验失败，已取消生成")
            self.verify(copy.jars, copy.runtime)
            (temp / ".ict-owner").write_text(name, encoding="ascii")
            temp.rename(target)
        except BaseException:
            shutil.rmtree(temp, ignore_errors=True)
            raise
        return target

    def rollback(self, name):
        target = checked(self.target(name))
        if target == self.root or bounded(target / ".ict-owner", 128) != name.encode():
            raise ValueError("拒绝处理非本任务副本")
        archive = target.parent.parent / "ICT-Mod-Archive"
        archive.mkdir(exist_ok=True)
        dest = checked(archive) / name
        if dest.exists():
            raise ValueError("归档已存在")
        target.rename(dest)
        return dest
