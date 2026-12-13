"""Copy only after preview, never delete the original game or rewrite launcher databases."""
from dataclasses import dataclass
from hashlib import sha256
import json
import os
from pathlib import Path
import shutil
import stat
from uuid import uuid4

from ..disk_space import root_path
from ..file_agent import _checked_path, _identity
from ..file_insights import MIB
from ..folder_draft import _relative


@dataclass(frozen=True)
class Move:
    root: Path
    parent: Path
    identity: tuple
    launcher: str
    folders: tuple
    files: tuple
    total: int

    def describe(self):
        return (f"{self.root}\n→ {self.parent} 下的独立目录\n{self.launcher} · {len(self.files)} 个文件 · "
                f"{self.total/MIB:.1f} MiB\n请先关闭游戏与启动器，另行备份存档。仅复制，不删除原件，不执行程序。"
                "\n包含所选目录全部普通文件，请确认范围。\n\n"+"\n".join(n for n,_ in self.files))


def prepare(folder, destination, check, *, check_space=True):
    root, parent = root_path(folder), root_path(destination)
    if root == Path(root.anchor) or parent.is_relative_to(root):
        raise ValueError("请选择具体游戏目录，输出位置应在其外。")
    folders, files, total = [], [], 0
    def fail(exc):
        raise exc
    for base, dirs, names in os.walk(root, onerror=fail):
        check()
        if len(files)+len(folders)+len(dirs)+len(names)>100000:
            raise ValueError("超过十万项，请使用启动器内置迁移。")
        for name in sorted(dirs+names):
            path = Path(base)/name
            info = _checked_path(root,path)
            rel = _relative(path.relative_to(root).as_posix())
            if stat.S_ISDIR(info.st_mode):
                folders.append(rel)
            elif stat.S_ISREG(info.st_mode):
                files.append((rel,_identity(info)))
                total += info.st_size
            else:
                raise ValueError("遇到特殊文件，停止。")
    if not files or (check_space and total>shutil.disk_usage(parent).free-16*MIB):
        raise ValueError("未找到普通文件或目标空间不足。")
    launcher = "未识别启动器，请人工核对"
    if (root.parent.name.casefold()=="common" and root.parent.parent.name.casefold()=="steamapps"
            or any(Path(f).name.lower() in {"steam_api.dll","steam_api64.dll"} for f,_ in files)):
        launcher = "Steam 线索"
    elif ".egstore" in folders:
        launcher = "Epic 线索"
    elif any(Path(f).name.startswith("goggame-") and f.endswith(".info") for f,_ in files):
        launcher = "GOG 线索"
    if len({n.casefold() for n,_ in files})!=len(files):
        raise ValueError("文件名大小写冲突。")
    return Move(root,parent,(_identity(root.stat())[:2],_identity(parent.stat())[:2]),
                launcher,tuple(sorted(folders)),tuple(sorted(files)),total)


def stream_hash(stream, check, sink=None):
    digest = sha256()
    while block := stream.read(MIB):
        check()
        digest.update(block)
        if sink:
            sink.write(block)
    return digest.hexdigest()


def copy_game(plan, check, *, confirmed=False):
    if confirmed is not True or prepare(plan.root, plan.parent,check)!=plan:
        raise ValueError("未确认或目录已变化，请重新预览。")
    out = plan.parent/("ICT-game-"+uuid4().hex)
    out.mkdir()
    holder = out/plan.root.name
    holder.mkdir()
    identity = _identity(holder.stat())[:2]
    hashes = {}
    def guard(path):
        _checked_path(plan.parent, path)
        if _identity(holder.stat())[:2] != identity:
            raise ValueError("输出位置变化。")
    try:
        for rel in plan.folders:
            check()
            folder = holder/rel
            guard(folder.parent)
            folder.mkdir()
        for rel, stamp in plan.files:
            check()
            source, target = plan.root/rel, holder/rel
            if _identity(_checked_path(plan.root,source))!=stamp:
                raise ValueError("源文件发生变化。")
            guard(target.parent)
            with source.open("rb") as inp, target.open("xb") as dest:
                if _identity(os.fstat(inp.fileno()))!=stamp:
                    raise ValueError("源文件已被替换。")
                hashes[rel] = stream_hash(inp,check,dest)
                if _identity(os.fstat(inp.fileno()))!=stamp:
                    raise ValueError("复制时源文件发生变化。")
            guard(target)
            with target.open("rb") as saved:
                if stream_hash(saved,check)!=hashes[rel]:
                    raise ValueError("文件校验失败。")
        check()
        if prepare(plan.root,plan.parent,check,check_space=False)!=plan:
            raise ValueError("复制期间源目录清单或文件发生变化，请关闭游戏并重新预览。")
        guard(out)
        with (out/"manifest.json").open("x",encoding="utf8") as stream:
            json.dump(hashes,stream,ensure_ascii=False)
    except Exception as exc:
        raise ValueError(f"未完成，请核对部分副本 {out}\n{exc}") from exc
    return f"已逐项校验 {len(hashes)} 份副本。\n{out}\n请在启动器中定位或验证文件，确认存档与启动正常前保留原目录。"
