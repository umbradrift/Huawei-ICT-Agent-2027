"""One authorized round of domain proposals. Workers have no execution handles."""
from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
from time import monotonic

from ..assistant.catalog import GROUPS
from ..assistant import budget
from ..assistant.tasks import short


def briefs(session,groups):
    session.require("ready")
    if not 2<=len(groups)<=session.s.get("workers",3) or len(set(groups))!=len(groups):
        raise ValueError("选择 2 个以上不同领域，数量不超过并行预算。")
    s = session.s
    if s.get("decisions",0)+len(groups)>s.get("calls",40):
        raise ValueError("任务剩余规划请求次数不足。")
    budget.check(s,len(groups))
    priorities = recommend(session)
    result = []
    for group in groups:
        if group not in GROUPS:
            raise ValueError("未知领域。")
        query = " ".join([s["goal"],*s["notes"][-3:]])[:4000]
        page = session.catalog.search(query,group,all_cards=True)
        preferred = priorities.get(group,[])
        cards = [c for c in page["cards"] if c["id"] not in s["denied"]]
        cards.sort(key=lambda c:c["id"] not in preferred)
        cards = cards[:6]
        if not cards:
            raise ValueError("该领域没有可使用的工具。")
        payload = session.payload()
        payload.update(goal=f"只负责{GROUPS[group]}领域。只返回 plan 动作，最多三步。"
                       "只能使用本次 manuals 且 source=0。不需要该领域时返回 ask。用户任务如下。\n"+s["goal"],
                       manuals=[session.catalog.tools[c["id"]].manual() for c in cards],
                       cards=cards,group=group,hints=[],query=query,page=0,more=False)
        result.append(payload)
    return result


def collaborate(session,requests,invoke,provider,stop,*,approved=False):
    if approved is not True or briefs(session,[r["group"] for r in requests])!=requests:
        raise ValueError("授权缺失或规划输入已变化。")
    if stop():
        return
    start = monotonic()
    limit = session.s.get("seconds",180)
    count = session.s.get("decisions",0)
    session.change("team_start",decisions=count+len(requests))
    def plan(pair):
        i,data = pair
        trace = dict(call=count+i,provider=provider+"/"+data["group"])
        try:
            trace["failed"] = True
            with budget.observe(trace):
                reply = invoke(deepcopy(data))
            trace["failed"] = False
            if (type(reply)!=dict or reply.get("action")!="plan" or set(reply)!={"action","steps"}
                    or type(reply["steps"])!=list or not 1<=len(reply["steps"])<=3):
                return [],trace
            allowed = {m["id"] for m in data["manuals"]}
            proposals = []
            for item in reply["steps"]:
                session.validate(item)
                if item["tool"] not in allowed or item["source"]!=0:
                    return [],trace
                proposals.append(dict(item,why=short(f"{data['group']} · "+item["why"][:150],180)))
            return proposals,trace
        except Exception:
            return [],trace
        finally:
            trace["ms"] = round((monotonic()-start)*1000)
    with ThreadPoolExecutor(max_workers=len(requests)) as pool:
        responses = list(pool.map(plan,enumerate(requests,1)))
    trace = (session.s.get("planner_trace",[])+[t for _,t in responses])[-100:]
    if stop() or monotonic()-start>=limit:
        session.change("team_stop",state="paused",planner_trace=trace,error="协作已停止或超时，未采用建议。")
        return
    from .capabilities import effect
    groups = {}
    for items,_ in responses:
        for item in items:
            if session.catalog.tools[item["tool"]].mode!="read":
                groups.setdefault(effect(item),set()).add(session.signature(item))
    conflicts = {name for name,choices in groups.items() if len(choices)>1}
    merged = []
    seen = {session.signature(r["step"]) for r in session.s["results"]}
    for items,_ in responses:
        for item in items:
            sig = session.signature(item)
            if effect(item) in conflicts:
                continue
            if sig not in seen and len(merged)+len(session.s["results"])<40:
                seen.add(sig)
                merged.append(item)
    missing = [r["group"] for r,(items,_) in zip(requests,responses) if not items]
    report = "以下领域未给出有效步骤，请核对范围 · "+"、".join(missing) if missing else ""
    if not merged:
        report = "没有可采用的新步骤，请手动调整或重新选择领域。"
    if conflicts:
        report += " 存在不同的写入或交接方案，均未采用，请手动核对 "+"、".join(sorted(conflicts))
    session.change("team_merge",state="review" if merged else "ready",queue=merged,error=report,
                   planner_trace=trace)


def recommend(session):
    """Recommend domains with pending evidence only. Do not send or reserve anything."""
    from .planning import propose
    from .intent import blocked
    s = session.s
    used = {r["tool"] for r in s["results"] if r["status"] in ("ok","confirmed")}
    candidates = {}
    for item in propose(session):
        key = item["tool"]
        if key in used or blocked(s,item):
            continue
        tool = session.catalog.tools[key]
        candidates.setdefault(tool.group,[]).append(key)
    limit = min(s.get("workers",3),max(0,s.get("calls",40)-s.get("decisions",0)))
    ranked = sorted(candidates,key=lambda group:-len(candidates[group]))
    return {group:candidates[group] for group in ranked[:limit]}
