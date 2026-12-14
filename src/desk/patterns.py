"""Mine successful local sequences. A draft contains only schema-checked public options."""
from collections import Counter
from copy import deepcopy
from difflib import unified_diff
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from ..assistant.tasks import Journal, Session
from ..companion.workflows import instantiate
from . import flows


def signature(items):
    return json.dumps(items,ensure_ascii=False,sort_keys=True,separators=(",",":"))


def observations(catalog,rows):
    for i in range(len(rows)):
        items = []
        for j,row in enumerate(rows[i:i+6],i):
            if row.get("sources") or row["status"] not in {"ok","confirmed","failed","missing"}:
                break
            item = row["step"]
            try:
                catalog.require(item["tool"],item["args"])
                source = item["source"]
                if source and not i<source<=j:
                    break
                safe = flows.generic(catalog,[item])[0]
            except (KeyError,ValueError,TypeError):
                break
            if source:
                safe["source"] -= i
            items.append(safe)
            success = row["status"] in {"ok","confirmed"}
            if len(items)>=2:
                yield j,signature(items),success
            if not success:
                break


def windows(catalog,rows):
    for _,stamp,success in observations(catalog,rows):
        if success:
            yield stamp


def discover(db,catalog,limit=12):
    counts = Counter()
    for key,_,state,_ in db.recent():
        if state=="done":
            counts.update(set(windows(catalog,db.load(key)["results"])))
    candidates = [(n,json.loads(key)) for key,n in counts.items() if n>=2]
    candidates.sort(key=lambda p:(-p[0],-len(p[1]),signature(p[1])))
    result = []
    for n,items in candidates:
        if any(n==prior and items==other[:len(items)] for prior,other in result):
            continue
        try:
            flows.verify(catalog,items,"复用本机历史步骤")
        except (ValueError,KeyError):
            continue
        result.append((n,items))
        if len(result)>=limit:
            break
    return result


def combine(catalog,left,right,goal):
    if not left or not right or len(left)+len(right)>40:
        raise ValueError("请选择两个非空流程，合计最多 40 步。")
    result = deepcopy(left)
    for item in deepcopy(right):
        if item["source"]:
            item["source"] += len(left)
        result.append(item)
    flows.verify(catalog,result,goal or "组合流程")
    return result


def compare(catalog,old,new):
    def render(data):
        yield "规划 "+data["route"]
        yield "分支 "+signature(data["rule"])
        for item in flows.generic(catalog,data["items"]):
            yield f"{catalog.tools[item['tool']].title} {signature(item['args'])} ← {item['source']}"
    return "\n".join(unified_diff(list(render(old)),list(render(new)),fromfile="所选修订",
                                  tofile="当前草稿",lineterm="")) or "两个版本结构相同。"


def portable(catalog,data):
    """Rebind templates without a previous endpoint, credentials or free-form text."""
    items = flows.generic(catalog,data["items"])
    flows.verify(catalog,items,"复用流程")
    rule = data["rule"]
    if rule and (set(rule)!={"when","tool"} or rule["when"] not in ("empty","error") or
                 rule["tool"] not in catalog.tools or catalog.tools[rule["tool"]].mode not in ("read","panel")):
        raise ValueError("分支已不兼容")
    return dict(items=items,rule=deepcopy(rule),route="default")


def dry_run(catalog,data,goal):
    """Exercise the actual ledger with synthetic receipts, no execution or workflow grants."""
    from ..assistant.catalog import Output
    from .dependencies import report
    items = instantiate(catalog,data["items"],lambda *_:"待填写")
    if data["route"] not in flows.ROUTES:
        raise ValueError("未知规划方式。")
    with TemporaryDirectory() as root:
        db = Journal(Path(root)/"sim.db")
        s = Session.create(db,catalog,goal or "测试流程")
        s.plan(items,recipe=True)
        rule = data["rule"]
        if rule:
            s.change("studio",branch=flows.branch(s,rule["when"],rule["tool"]))
        lines = [report(s,items)]
        while s.s["queue"]:
            item = s.s["queue"][0]
            tool = s.validate(item)
            fake = {"files":{"sample":"placeholder"}} if tool.mode=="create" or tool.key in {
                "download","find","dated_find","locate_game","word","excel","slides","pdf","translate",
                "batch","game_clip","daily_lab","submit_pack","webdesk"} else {}
            s.record(Output("模拟记录",receipt=fake,metrics={"count":1}))
            s = Session(db,catalog,db.load(s.s["id"]))
        if len(s.s["results"])!=len(items):
            raise ValueError("模拟交接未达到最后一步，请核对依赖。")
        lines.append("模拟成功路径逐步重开通过，不代表工具或实际文件可用。")
        if rule:
            probe = Session.create(db,catalog,goal or "模拟分支")
            probe.plan(items,recipe=True)
            probe.change("studio",branch=rule)
            for _ in items:
                key = probe.s["queue"][0]["tool"]
                if rule["when"]=="error" or key in ("find","dated_find"):
                    probe.record(Output("模拟异常",status="failed" if rule["when"]=="error" else "ok",
                                        metrics={"count":0}))
                    lines.append("模拟切换到 "+probe.s["queue"][0]["tool"] if probe.s["queue"]
                                 else "本次没有可用替代步骤，请检查分支。")
                    break
                probe.record(Output("模拟成功",receipt={"files":{"sample":"placeholder"}}))
            else:
                lines.append("未找到可触发空结果分支的搜索步骤。")
        return "\n".join(lines)


def ranked_history(db,catalog,limit=12):
    """One observation per closed task and structure. Latest attempt wins."""
    history = {}
    for key,_,state,_ in db.recent():
        if state not in ("done","cancelled"):
            continue
        rows = db.load(key)["results"]
        outcomes = {}
        for _,stamp,success in sorted(observations(catalog,rows)):
            if state=="done" or not success:
                outcomes[stamp] = success
        for stamp,result in outcomes.items():
            history.setdefault(stamp,[]).append(result)
    ranked = []
    for stamp,series in history.items():
        wins = sum(series)
        if wins<2:
            continue
        items = json.loads(stamp)
        alert = series[:2]==[False,False]
        label = "近期连续失败，建议回退" if alert else (
            "推荐复用" if wins>=3 and all(series[:3]) else "建议试用")
        ranked.append((alert,-(wins+1)/(len(series)+2),-wins,-len(items),stamp,label,len(series)))
    result = []
    for _,_,neg,_,stamp,label,count in sorted(ranked):
        items = json.loads(stamp)
        if any(-neg==w and count==n and label==l and items==other[:len(items)]
               for l,w,n,other in result):
            continue
        try:
            flows.verify(catalog,items,"复用本机历史步骤")
        except (KeyError,ValueError):
            continue
        result.append((label,-neg,count,items))
        if len(result)>=limit:
            break
    return result
