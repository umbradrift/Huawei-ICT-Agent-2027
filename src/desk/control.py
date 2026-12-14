"""Dashboard projections, planner probes, data-only extensions and session settings."""
from collections import Counter
from contextlib import closing
import json
from pathlib import Path
import sqlite3
from statistics import mean
from tempfile import TemporaryDirectory
from time import monotonic

from ..assistant.tasks import Journal,Session,STATES,step

ROLES = {"ICT_CHAT":"对话与规划","ICT_VISION":"视觉","ICT_EMBEDDING":"向量",
         "ICT_SEARCH_AUDIT":"搜索审核","ICT_BROWSER_AUDIT":"网页审核","AGENTARTS_RUNTIME":"华为云规划"}


def validate_extension(data,catalog):
    if (not isinstance(data,dict) or set(data)!={"name","steps","version"} or data["version"]!="ICT-extension-1"
            or not isinstance(data["name"],str) or not 1<=len(data["name"].strip())<=48
            or not data["name"].isprintable() or type(data["steps"])!=list or not 1<=len(data["steps"])<=12):
        raise ValueError("无效的声明式扩展。")
    result = []
    for raw in data["steps"]:
        if type(raw)!=dict or set(raw)!={"tool","args","source"} or type(raw["args"])!=dict:
            raise ValueError("扩展只支持工具编号、选项和引用。")
        key = raw["tool"]
        if type(key)!=str or key not in catalog.tools:
            raise ValueError("扩展包含未知工具。")
        tool = catalog.tools[key]
        args = raw["args"]
        if set(args)!=set(tool.args) or any(args[k] is not None for k,t in tool.args.items() if type(t)==str):
            raise ValueError("自由文本参数必须为 null，使用时再输入。")
        tool.validate({k:("待填写" if type(tool.args[k])==str else v) for k,v in args.items()})
        source = raw["source"]
        if type(source)!=int or not 0<=source<=len(result):
            raise ValueError("扩展引用无效。")
        result.append(step(key,args,source,"扩展 · "+data["name"]))
    with TemporaryDirectory() as tmp:
        sample = Session.create(Journal(Path(tmp)/"check.db"),catalog,"本机验证，不执行")
        from ..companion.workflows import instantiate
        sample.plan(instantiate(catalog,result,lambda *_:"待填写"),recipe=True)
    return result


def flow(state,catalog):
    from .objectives import planned_joins
    joins = planned_joins(state,state["queue"])
    joins.update({row["id"]:row["sources"] for row in state["results"] if row.get("sources")})
    result = []
    steps = [(r["step"],r["status"]) for r in state["results"]]+[(s,"待处理") for s in state["queue"]]
    for i,(item,status) in enumerate(steps,1):
        tool = catalog.tools.get(item["tool"])
        dependency = f"引用 #{item['source']}" if item["source"] else "独立输入"
        if i in joins:
            ids = joins[i]
            dependency = "汇合 "+"、".join(f"#{n}" for n in ids) if len(ids)<=3 else f"汇合 {len(ids)} 路"
        result.append((i,tool.title if tool else item["tool"],dependency,status))
    return result


def metrics(journal):
    recent = journal.recent()
    counts,tools = Counter(),Counter()
    elapsed = []
    calls,manual,ok,measured,times = 0,0,0,0,[]
    for key,_,state,_ in recent:
        s = journal.load(key)
        counts[state] += 1
        calls += s.get("decisions",0)
        for row in s["results"]:
            tools[row["tool"]] += 1
            if "elapsed_ms" in row:
                elapsed.append(row["elapsed_ms"])
            if row["status"] in ("confirmed","unconfirmed"):
                manual += 1
            if row["status"] not in ("withdrawn","undo_pending"):
                measured += 1
                ok += int(row["status"] in ("ok","confirmed"))
        times.extend(t["ms"] for t in s.get("planner_trace",[]))
    def rate(n):
        return f"{n/measured:.1%}" if measured else "暂无"
    return "\n".join([f"最近 {len(recent)} 个任务 · {calls} 次规划请求",
                      " · ".join(f"{STATES[k]} {v}" for k,v in counts.items()),
                      f"步骤成功或用户确认 {ok}/{measured} · {rate(ok)}    人工核对占比 {rate(manual)}",
                      f"规划响应均值 {mean(times):.0f} ms · {len(times)} 个有效样本" if times else "暂无规划耗时样本",
                      f"直接执行耗时均值 {mean(elapsed):.0f} ms · {len(elapsed)} 步" if elapsed else "暂无直接执行耗时。",
                      "不统计已撤回项。核对占比不等于所有人工操作占比，结果质量仍需人工验收。",
                      "常用工具",*[f"{k}    {n}" for k,n in tools.most_common(15)]])


def trace(path,key):
    with closing(sqlite3.connect(path)) as db:
        events = db.execute("SELECT rev,at,kind FROM assistant_events WHERE task=? ORDER BY rev DESC LIMIT 100",
                            (key,)).fetchall()
    return "\n".join(f"r{rev} · {when[:19]} UTC · {kind}" for rev,when,kind in events)


def probe(runtime,catalog):
    """Exercise transport + local decision validation without invoking an actual tool."""
    with TemporaryDirectory() as tmp:
        session = Session.create(Journal(Path(tmp)/"probe.db"),catalog,"只读查看电脑硬件，先给出计划")
        start = monotonic()
        reply = runtime.invoke(session.s["id"],session.payload())
        session.decide(reply)
        return (f"已验证一次规划响应 · {reply['action']} · {(monotonic()-start)*1000:.0f} ms\n"
                f"会话 {session.s['id']} · 未执行设备动作。")


def estimate(journal,direct,agentarts):
    """Scenario based on user-supplied mean cost per request, never a provider invoice."""
    from decimal import Decimal
    import re
    prices = {}
    for route,raw in (("direct",direct),("agentarts",agentarts)):
        if not re.fullmatch(r"[0-9]{1,6}(?:\.[0-9]{1,8})?",raw.strip()):
            raise ValueError("请填写每次规划的非负平均费用，小数位最多 8 位。")
        prices[route] = Decimal(raw.strip())
    counts = Counter()
    unknown = 0
    for key,_,_,_ in journal.recent():
        s = journal.load(key)
        seen = set()
        for entry in s.get("planner_trace",[]):
            route = entry.get("provider","").split("/",1)[0]
            n = entry.get("call")
            if route in prices and type(n)==int and 1<=n<=s.get("decisions",0) and n not in seen:
                counts[route] += 1
                seen.add(n)
        unknown += max(0,s.get("decisions",0)-len(seen))
    total = sum(prices[k]*counts[k] for k in prices)
    return "\n".join([
        f"最近最多 200 项任务 · 规划估算 ¥{total:.6f}",
        *(f"{k} · {counts[k]} 次 × ¥{prices[k]}" for k in prices),
        f"另有 {unknown} 次缺少可归类的请求记录，未计入。",
        "使用本次填写的平均单价。规划尝试可能失败或未计费，未计入视觉、向量和其他专项费用。实际费用以服务账单为准。"])
