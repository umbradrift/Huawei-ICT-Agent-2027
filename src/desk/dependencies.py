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
              re.search(r"先.{0,100}(?:再|后|才)|然后|之后|再|汇合|一并为|汇集|合在一起|汇总以上|完成后|才可|接着|依次|逐个|串行|不要并行|禁止并行",
                        " ".join([state["goal"],*state["notes"]])))


def graph(session, items):
    from .planning import READS
    state = session.s
    session.validate_plan(items,model=False,recipe=True)
    start = len(state["results"])+1
    strict = ordered(state)
    workers = max(1,min(4,state.get("workers",3)))
    from .objectives import planned_joins
    joins = planned_joins(state,items)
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
        after.update(joins.get(n,()))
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
        if row.get("sources"):
            evidence += " · 来自 "+"、".join(f"#{n}" for n in row["sources"])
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


def join_inputs(session, item, sources, *, verify=False):
    """Bind whole outputs in the chosen order. No candidate paths or external grants."""
    from pathlib import Path
    from ..assistant.outputs import verified_files, safe_name
    from ..assistant.exchange import CARDS
    key = item["tool"]
    if (item["source"] or key not in set(CARDS) | {"checked_zip"}
            or type(sources)!=tuple or not 2<=len(sources)<=40
            or any(type(n)!=int or not 1<=n<=len(session.s["results"]) for n in sources)
            or len(set(sources))!=len(sources)):
        raise ValueError("请选择至少两个不同的已完成结果。")
    allowed = CARDS[key][-1] if key in CARDS else None
    names, hashes = set(), {}
    for n in sources:
        row = session.s["results"][n-1]
        receipt = row["receipt"]
        if row["status"]!="ok" or not receipt.get("files"):
            raise ValueError(f"结果 #{n} 已失效或没有副本。")
        root = Path(receipt["root"])
        for name,digest in receipt["files"].items():
            path = root / safe_name(name)
            if allowed and path.suffix.lower() not in allowed:
                raise ValueError(f"结果 #{n} 文件格式不匹配。")
            if path.name.casefold() in names:
                raise ValueError("多路输入存在同名文件，请分别处理。")
            names.add(path.name.casefold())
            hashes[path] = digest
        if verify:
            verified_files(receipt)
    return hashes


def recovery_draft(session):
    """Preserve independent work when substituting a failed step. Never replace a required producer with a panel."""
    from .planning import ALTERNATIVES
    from .execution import retry_tail
    from ..assistant.tasks import step
    s = session.s
    if ordered(s) or s.get("retry_ordered") or s.get("retry_rebased"):
        return []
    try:
        tail = retry_tail(session)
        failed = s["results"][-1]["tool"]
        if sum(r["tool"]==failed and r["status"] in ("failed","missing") for r in s["results"])>1:
            return []
        key = ALTERNATIVES.get(s["results"][-1]["tool"])
        if (not key or key in s["denied"] or key not in session.catalog.tools
                or any(r["tool"]==key for r in s["results"])
                or any(p["tool"]==key or p["source"]==len(s["results"])+1 for p in tail[1:])):
            return defer_blocked(session,tail)
        draft = [step(key,why="失败后的替代方案，请重新核对。"),*tail[1:]]
        session.validate_plan(draft,model=False,recipe=True)
        return draft
    except ValueError:
        return []


def repair_graph(session, broken):
    """Build a minimal forward slice. No output contents or old grants are copied."""
    s = session.s
    session.require("ready")
    rows = s["results"]
    if s["queue"] or s.get("retry_tail") or not broken or not set(broken)<={
            r["id"] for r in rows if r["status"]=="ok" and r["receipt"].get("files")}:
        raise ValueError("需先处理待办，或选择有效的历史副本。")
    replaced = {r["replaces"] for r in rows if r.get("replaces") and r["status"]=="ok"}
    remap, links, draft = {}, {}, []
    for row in rows:
        n = row["id"]
        if n in replaced:
            continue
        item = deepcopy(row["step"])
        parents = row.get("sources",[])
        if n not in broken and item["source"] not in remap and not remap.keys() & set(parents):
            continue
        if row["status"] not in ("ok","confirmed"):
            continue
        tool = session.catalog.tools[item["tool"]]
        if tool.mode not in ("read","create") or tool.source not in ("files","convert"):
            raise ValueError("依赖链涉及专项操作，请单独规划。")
        remap[n] = len(rows)+len(draft)+1
        item["source"] = remap.get(item["source"],item["source"])
        if parents:
            links[str(remap[n])] = [remap.get(p,p) for p in parents]
        item["why"] = f"重建原结果 #{n}，请重新核对输入和输出位置。"
        draft.append(item)
    session.validate_plan(draft,model=False,recipe=True)
    return draft,links,{str(new):old for old,new in remap.items()}
