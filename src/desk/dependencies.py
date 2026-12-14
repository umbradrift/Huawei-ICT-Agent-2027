"""Conservative task graph. Group adjacent independent probes, never reorder writes."""
from copy import deepcopy
from dataclasses import dataclass
import re

from ..assistant.catalog import MODES


@dataclass(frozen=True)
class Node:
    number: int
    tool: str
    source: int
    after: tuple
    wave: int
    independent: bool


def ordered(state):
    return (bool(state.get("branch")) or
              re.search(r"先.{0,100}(?:再|后|才)|然后|之后|再|完成后|才可|接着|依次|逐个|串行|不要并行|禁止并行",
                        " ".join([state["goal"],*state["notes"]])))


def graph(session, items):
    from .planning import READS
    state = session.s
    session.validate_plan(items,model=False,recipe=True)
    start = len(state["results"])+1
    strict = ordered(state)
    workers = max(1,min(4,state.get("workers",3)))
    waves = []
    for n,item in enumerate(items,start):
        tool = session.catalog.tools[item["tool"]]
        independent = bool(not strict and tool.key in READS and tool.mode=="read"
                           and tool.source=="none" and not item["source"])
        if (not waves or not independent or not waves[-1][0].independent or
                len(waves[-1])>=workers or any(prev.tool==tool.key for prev in waves[-1])):
            waves.append([])
        after = {node.number for node in waves[-2]} if len(waves)>1 else set()
        if item["source"]:
            after.add(item["source"])
        waves[-1].append(Node(n,tool.key,item["source"],tuple(sorted(after)),len(waves),independent))
    return waves


def batch_size(session):
    first = graph(session,session.s["queue"])[0]
    return len(first) if first[0].independent else 0


def report(session,items):
    waves = graph(session,items)
    lines = [f"共 {len(waves)} 轮 · 同轮只读检查可在确认后并行"]
    for wave in waves:
        for node in wave:
            tool = session.catalog.tools[node.tool]
            deps = "、".join(f"#{n}" for n in node.after) or "无"
            source = f" · 文件来自结果 #{node.source}" if node.source else ""
            lines.append(f"第{node.wave}轮 #{node.number} {tool.title} · {MODES[tool.mode]} · 前置 {deps}{source}")
    return "\n".join(lines)


def recover_batch(session, outputs):
    """Retry only unmet checks. Rebase downstream references past consumed result IDs."""
    state = session.s
    if any(out.status not in {"ok","failed","missing","stopped"} for out in outputs):
        return []
    queue = state["queue"]
    failed = [deepcopy(item) for item,out in zip(queue,outputs) if out.status!="ok"]
    if not failed:
        return []
    offset = len(state["results"])+len(outputs)
    tail = deepcopy(queue[len(outputs):])
    for item in tail:
        if item["source"]>offset:
            item["source"] += len(failed)
    return failed+tail if offset+len(failed)+len(tail)<=40 else []


def ledger(session):
    from .objectives import describe
    s = session.s
    lines = [describe(s)]
    for row in s["results"]:
        tool = session.catalog.tools[row["tool"]]
        files = len(row.get("receipt",{}).get("files",{}))
        evidence = f" · 已记录 {files} 份文件指纹" if files else ""
        lines.append(f"#{row['id']} {tool.title} · {row['status']}{evidence}")
    if s["queue"]:
        lines.append(report(session,s["queue"]))
    elif s.get("retry_tail"):
        lines.append("可用「重试」恢复未完成的步骤，需再次确认。")
    return "\n".join(filter(None,lines)) or "尚无步骤，请先拆解目标。"

def defer_blocked(session,items):
    """Stable partition of a failed root and its descendants. Only return a reviewed draft."""
    s = session.s
    start = len(s["results"])+1
    if (not items or ordered(s) or s.get("retry_rebased") or s.get("retry_ordered")
            or not s["results"]):
        return []
    last = s["results"][-1]
    empty = (last["status"]=="ok" and last["tool"] in ("find","dated_find","locate_game")
             and not session.file_count(last))
    if not empty and last["status"] not in ("missing","failed"):
        return []
    if any(session.catalog.tools[item["tool"]].mode not in ("read","create") for item in items):
        return []
    blocked,ready = set(),[]
    for number,item in enumerate(items,start):
        if number==start or item["source"] in blocked:
            blocked.add(number)
        else:
            ready.append(number)
    if not ready:
        return []
    order = ready+sorted(blocked)
    remap = {old:new for new,old in enumerate(order,start)}
    draft = []
    for number in order:
        item = deepcopy(items[number-start])
        item["source"] = remap.get(item["source"],item["source"])
        draft.append(item)
    try:
        session.validate_plan(draft,model=False,recipe=True)
    except ValueError:
        return []
    return draft
