"""Bounded execution of reviewed, linear copy-only segments. Never persist consent."""
from copy import deepcopy
from dataclasses import replace
from importlib.util import find_spec
from pathlib import Path
import shutil

from ..assistant.tasks import Conflict
from ..assistant.outputs import verified_files
from .delivery import COPY_TOOLS
from .intent import compare
from .objectives import describe, size


def failure(exc):
    # Only fixed descriptions may enter the model-facing task summary.
    if isinstance(exc, (ImportError, ModuleNotFoundError)):
        return "依赖缺失，请检查安装环境，再重新申请本步骤。"
    if isinstance(exc, FileNotFoundError):
        return "输入或程序不存在，请重新定位。"
    if isinstance(exc, PermissionError):
        return "访问被拒绝，请检查文件占用与目录权限。"
    if isinstance(exc, TimeoutError):
        return "调用超时，请核实是否产生结果后再重试。"
    if isinstance(exc, OSError):
        return "存储空间不足，请更换输出目录。" if exc.errno == 28 else "读写异常，请检查来源与输出位置。"
    if isinstance(exc, ValueError):
        return "输入或结果校验未通过，核对格式、大小和文件版本。"
    return "该步骤失败，请核对输入、依赖和权限。"


def prerequisites(items):
    from .capabilities import DEPENDS
    checks = {**DEPENDS,"fit_copy":("PIL","pypdf")}
    return sorted({name for p in items for name in checks.get(p["tool"],()) if find_spec(name) is None})


def preview(session, items):
    lines = [describe(session.s), compare(session, items)]
    missing = prerequisites(items)
    if missing:
        lines.append("检查适用格式的依赖 · "+", ".join(missing))
    if any(p["tool"] == "fit_copy" for p in items):
        lines.append("若选择视频，请先确认已安装 FFmpeg。")
    from .dependencies import report
    lines.append(report(session,items))
    copies = sum(session.catalog.tools[p["tool"]].mode == "create" for p in items)
    panels = sum(session.catalog.tools[p["tool"]].mode == "panel" for p in items)
    lines.append(f"预计 {len(items)} 步，新增 {copies} 组副本，需交接 {panels} 次。")
    return "\n".join(filter(None, lines))


def resize(session, text):
    """A narrow edit. No new authority and no changes to completed work."""
    import re
    if not re.fullmatch(r"(?:把)?(?:体积|大小|限制|上限|体积上限)?(?:改成|改为|调整为|改到|压到)\s*"
                        r"\d+(?:\.\d+)?\s*(?:MB|MiB|KB|KiB|兆)(?:以内|以下)?[。！]?", text.strip(), re.I):
        return False
    steps = deepcopy(session.s["queue"])
    targets = [p for p in steps if p["tool"] in ("fit_copy","checked_zip","compact_pdf")]
    if len(targets) != 1:
        return False
    maximum = size(text)
    if maximum is None:
        return False
    session.require("review","paused")
    targets[0]["args"]["maximum"] = maximum
    session.validate_plan(steps, model=False, recipe=True)
    session.change("resize", queue=steps, notes=session.s["notes"]+[text.strip()], state="review",
                   branch=session.s.get("branch",{}), question="", error="")
    return True


def segment(session):
    session.require("review")
    s = session.s
    if s.get("repair_links"):
        raise ValueError("重建多路输入时请逐步核对。")
    chosen = []
    for i, item in enumerate(s["queue"][:4]):
        key = item["tool"]
        if key not in COPY_TOOLS | {"backup","restore"} or (i and item["source"] != len(s["results"])+i):
            break
        if key == "checked_zip" and i:
            break
        session.validate(item, planned=chosen)
        chosen.append(deepcopy(item))
        if key == "named_copy":
            break
    if s.get("branch"):
        raise ValueError("含条件分支的计划请逐步核对。")
    if len(chosen) < 2:
        raise ValueError("仅支持队首连续 2–4 步的本机副本处理，每步须直接使用上一步的输出。")
    return (s["id"], s["rev"]), chosen


def preflight(items, ctx):
    if not ctx.destination or not Path(ctx.destination).is_dir():
        raise ValueError("请重新选择输出目录。")
    if any(p["tool"] in {"compact_pdf","report_pdf"} for p in items) and prerequisites([{"tool":"report_pdf"}]):
        raise ValueError("缺少 PDF 导出依赖，请检查 reportlab 和 pypdf。")
    if ctx.inputs:
        total = 0
        for path in ctx.inputs:
            info = Path(path).stat()
            total += info.st_size
            if ctx.identities:
                from ..file_agent import _identity
                if ctx.identities.get(Path(path)) != _identity(info):
                    raise ValueError("批准后输入发生变化，请重新选择。")
        if shutil.disk_usage(ctx.destination).free < total:
            raise ValueError("可用空间小于输入大小，请选择其他目录。")


def run_segment(session, snapshot, ctx, name="", *, approved=False):
    if approved is not True or (session.s["id"], session.s["rev"]) != snapshot[0] or segment(session) != snapshot:
        raise ValueError("缺少本次授权或待审计划已变化。")
    _, items = snapshot
    if items[-1]["tool"] == "named_copy":
        from .delivery import validate_stem
        validate_stem(name,items[-1]["args"]["rule"])
    preflight(items,ctx)
    for i,item in enumerate(items):
        if ctx.cancel() or session.s["state"] != "review":
            break
        if not session.s["queue"] or session.s["queue"][0] != item:
            raise Conflict("待审步骤已变化，剩余授权失效。")
        current = ctx if not i else replace(ctx,inputs=(),identities={},hashes={},token="",
                                            text=name if item["tool"]=="named_copy" else "")
        session.perform(current)
        if session.s["state"] in ("running","verify"):
            break
        row = session.s["results"][-1]
        if row["status"] != "ok" or not row["receipt"].get("files"):
            break


def retry_tail(session):
    s = session.s
    tail = s.get("retry_tail",[])
    if not tail or s["queue"] or s["state"] not in ("paused","ready"):
        return []
    # The failed attempt consumed an ID. Shift only references into the old tail.
    result = deepcopy(tail)
    for item in result:
        if not s.get("retry_rebased") and item["source"] >= len(s["results"]):
            item["source"] += 1
    session.validate_plan(result, model=False, recipe=True)
    return result


def undo_plan(session, first):
    rows = session.s["results"]
    chosen = set()
    for row in rows:
        if row["id"] == first or row["step"]["source"] in chosen or chosen.intersection(row.get("sources",())):
            chosen.add(row["id"])
    ordered = [r for r in reversed(rows) if r["id"] in chosen and r["status"] == "ok"
               and r["receipt"].get("files")]
    return ordered


def undo_chain(session, rows, cancel, *, approved=False):
    if approved is not True or not rows or undo_plan(session, rows[-1]["id"]) != rows:
        raise ValueError("撤回计划已变化或未经确认。")
    for row in rows:
        if cancel():
            return
        verified_files(row["receipt"])
    for row in rows:
        if cancel():
            return
        session.undo(row["id"])
