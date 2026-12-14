"""Create only new, bounded output directories and verify the actual bytes on disk."""
from hashlib import sha256
from pathlib import Path
import os
import re
import stat

from ..disk_space import root_path
from ..file_agent import _checked_path, _identity
from ..file_insights import MIB, read_checked
from ..folder_draft import _relative
from .catalog import Output

LIMIT = 128*MIB


def safe_name(name):
    if (not name or len(name) > 200 or _relative(name) != name or len(name.split("/")) > 12
            or not name.isprintable() or any(x.startswith(".") for x in name.split("/"))):
        raise ValueError("输出名称不安全。")
    return name


def inputs(ctx, allowed=None, maximum=60, limit=LIMIT):
    if not 1 <= len(ctx.inputs) <= maximum:
        raise ValueError(f"请提供 1 至 {maximum} 个文件。")
    items = {}
    for value in ctx.inputs:
        ctx.check()
        path = Path(value).absolute()
        root = root_path(path.parent)
        info = _checked_path(root, path)
        if not stat.S_ISREG(info.st_mode) or (allowed and path.suffix.lower() not in allowed):
            raise ValueError("不支持所选文件类型。")
        name = safe_name(path.name)
        if name.casefold() in {k.casefold() for k in items}:
            raise ValueError("有同名文件，请分批操作。")
        items[name] = read_checked(root, path, info, limit)
        ctx.verify(path, info, sha256(items[name]).hexdigest())
        limit -= len(items[name])
    return items


def output_dir(destination, token):
    if not destination or not re.fullmatch("[a-f0-9]{32}", token):
        raise ValueError("缺少本次授权的输出位置或步骤编号。")
    return root_path(destination) / ("ICT-" + token)


def publish(ctx, files, label, *, versions=None):
    ctx.check()
    if not 1 <= len(files) <= 500 or sum(map(len, files.values())) > LIMIT:
        raise ValueError("空输出或超过 500 项、128 MiB 限制。")
    hashes = {safe_name(k): sha256(v).hexdigest() for k, v in files.items()}
    if len(set(k.casefold() for k in hashes)) != len(files):
        raise ValueError("输出名称重复。")
    if versions is not None and set(versions)!=set(files):
        raise ValueError("版本与输出文件不匹配")
    root = output_dir(ctx.destination, ctx.token)
    paths = {k.casefold() for k in hashes}
    for name in paths:
        if any(p.as_posix() in paths for p in Path(name).parents):
            raise ValueError("文件名与目录冲突。")
    root.mkdir()
    identity = _identity(_checked_path(root.parent, root))[:2]
    receipt = {"root": str(root), "files": hashes, "identity": list(identity)}
    if versions is not None:
        receipt["versions"] = dict(versions)
    checkpoint = getattr(ctx,"before_write",None)
    if checkpoint:
        checkpoint(receipt)
    try:
        for name, data in files.items():
            ctx.check()
            path = root / name
            for folder in reversed(path.parents):
                if folder != root and folder.is_relative_to(root):
                    _checked_path(root, folder.parent)
                    folder.mkdir(exist_ok=True)
            _checked_path(root, path.parent)
            if _identity(root.stat())[:2] != identity:
                raise ValueError("输出目录已变化。")
            with path.open("xb") as stream:
                stream.write(data)
                stream.flush()
                os.fsync(stream.fileno())
        verified_files(receipt)
    except Exception as exc:
        # Do not delete unexpected content after a crash, cancellation or directory swap.
        return Output("未完成写入或校验，请人工核对部分输出。", f"{root}\n{exc}", status="failed")
    return Output(f"{label}，已对 {len(files)} 个新文件逐一校验 SHA-256。",
                  str(root) + "\n" + "\n".join(hashes), {"files": len(files),
                  "bytes": sum(map(len, files.values()))}, receipt)


def receipt_root(receipt, *, withdrawn=False):
    root = root_path(receipt["root"])
    prefix = "ICT-withdrawn-" if withdrawn else "ICT-"
    if (not re.fullmatch(prefix + r"[0-9a-f]{32}", root.name)
            or list(_identity(root.stat())[:2]) != receipt["identity"]):
        raise ValueError("原输出目录身份已变化。")
    return root


def verified_files(receipt, *, withdrawn=False):
    root = receipt_root(receipt,withdrawn=withdrawn)
    expected = receipt["files"]
    folders = {p for name in expected for p in (root / safe_name(name)).parents if p.is_relative_to(root)}
    seen = set()
    for base, dirs, files in os.walk(root, onerror=lambda e: (_ for _ in ()).throw(e)):
        for name in dirs + files:
            path = Path(base) / name
            info = _checked_path(root, path)
            if stat.S_ISDIR(info.st_mode) and path in folders:
                continue
            rel = path.relative_to(root).as_posix()
            if (rel not in expected or not stat.S_ISREG(info.st_mode) or info.st_nlink != 1
                    or read_checked(root, path, info, LIMIT, digest=True) != expected[rel]):
                raise ValueError("输出含额外项目或内容已变化，停止交接及撤回。")
            seen.add(rel)
    if seen != set(expected):
        raise ValueError("缺失已登记的输出。")
    return tuple(root / name for name in expected)


def withdraw(receipt, destination):
    verified_files(receipt)
    root = Path(receipt["root"])
    if (destination.parent != root.parent or not re.fullmatch(r"ICT-withdrawn-[a-f0-9]{32}", destination.name)
            or os.path.lexists(destination)):
        raise ValueError("撤回位置不可用。")
    root.rename(destination)
    return str(destination)
