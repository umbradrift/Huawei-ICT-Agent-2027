"""Bounded draft workflows. Persist no file paths, grants or arbitrary executable steps."""
from copy import deepcopy
from tempfile import TemporaryDirectory
from pathlib import Path
import os
import re
import time

from ..assistant.tasks import Session, Journal, step
from .planning import propose,READS

ROUTES = {"default":"继承工作台","auto":"本机优先，复杂任务沿用已选规划服务",
          "offline":"仅本机规则规划","direct":"对话模型","agentarts":"智果运行时"}


def route(session,team=False,*,prefer_local=False):
    from .intent import intent
    text,denied,_,_,_ = intent(session.s)
    if "network" in denied or re.search("仅本机|只在本机|离线规划|离线处理",text):
        return "offline"
    mode = session.s.get("route","default")
    automatic = mode=="auto" or (mode=="default" and prefer_local)
    if automatic and not team and not session.s["hints"]:
        from .objectives import parse,local_evidence
        goals = parse(session.s)
        if goals and goals.questions:
            return "offline"
        if session.s.get("retry_tail") or local_evidence(session.s):
            return "offline"
        if not session.s["results"] and not (goals and goals.review):
            suggestions = propose(session)
            if not goals and len(suggestions)==1 and re.search(r"然后|接着|并且|再帮|[，,；;].{2,}",text):
                suggestions = []
            if suggestions and all("按语义匹配" not in r["why"] for r in suggestions):
                return "offline"
    if mode in ("auto","default"):
        mode = os.getenv("ICT_PLANNER","direct").strip()
    if mode not in ("direct","agentarts","offline"):
        raise ValueError("未知规划服务，请重新选择。")
    return mode


def first_manuals(session):
    """Preview at most two explicitly requested, visible manuals before remote planning."""
    from ..assistant.exchange import CUES
    from .intent import blocked
    from ..assistant.tasks import step
    s = session.s
    if s["expanded"] or s["results"] or s["notes"] or s["turns"] or s["hints"] or s["error"]:
        return []
    selected = []
    for card in session.cards()["cards"]:
        key = card["id"]
        if key in CUES and re.search(CUES[key],s["goal"]) and not blocked(s,step(key)):
            selected.append(key)
    return selected if len(selected)<=2 else []


def edit(items,order):
    """Rebase dependent input references after a move or deletion. Refuse orphaned edges."""
    if len(order)!=len(set(order)) or any(i<0 or i>=len(items) for i in order):
        raise ValueError("步骤编号无效。")
    positions = {i+1:n+1 for n,i in enumerate(order)}
    result = []
    for i in order:
        item = deepcopy(items[i])
        if item["source"]:
            index = positions.get(item["source"])
            if not index or index>len(result):
                raise ValueError("请先解除文件引用，或保留上游步骤在前。")
            item["source"] = index
        result.append(item)
    return result


def generic(catalog,items):
    result = []
    for item in items:
        tool = catalog.tools[item["tool"]]
        args = {k:None if isinstance(spec,str) else item["args"][k] for k,spec in tool.args.items()}
        result.append(step(tool.key,args,item["source"],"流程模板，重新核对输入"))
    return result


def verify(catalog,items,goal):
    from ..companion.workflows import instantiate
    with TemporaryDirectory() as tmp:
        s = Session.create(Journal(Path(tmp)/"preview.db"),catalog,goal)
        plan = instantiate(catalog,items,lambda *_:"待填写")
        s.plan(plan,recipe=True)


def branch(session,condition,tool):
    if not tool:
        return {}
    target = session.catalog.tools[tool]
    if target.args or target.mode not in ("read","panel") or tool in session.s["denied"]:
        raise ValueError("分支只能生成不含参数的检查或专项申请。")
    if condition not in ("empty","error"):
        raise ValueError("条件未知。")
    return dict(when=condition,tool=tool)


def fallback(session,output):
    state = session.s
    rule = state.get("branch")
    if not rule or len(state["results"])>=39:
        return None
    empty = (state["queue"][0]["tool"] in {"find", "dated_find"} and output.status=="ok" and
             output.metrics.get("count")==0 and not output.metrics.get("partial"))
    if not ((rule["when"]=="empty" and empty) or
            (rule["when"]=="error" and output.status in ("missing","failed"))):
        return None
    key = rule["tool"]
    if key==state["queue"][0]["tool"] or any(r["tool"]==key for r in state["results"]):
        return None
    try:
        branch(session,rule["when"],key)
        item = step(key,why="已命中流程条件，须重新批准。")
        session.validate(item)
    except (KeyError,ValueError):
        return None
    return item


def repeat(catalog,items,index,n):
    item = items[index]
    t = catalog.tools[item["tool"]]
    if item["tool"] not in READS or item["source"] or t.mode!="read" or not 2<=n<=4 or len(items)+n-1>40:
        raise ValueError("只允许将独立只读检查展开为 2–4 次，总步数不超过 40。")
    result = deepcopy(items)
    for p in result:
        if p["source"]>index+1:
            p["source"] += n-1
    result[index:index] = [deepcopy(item) for _ in range(n-1)]
    return result


CASES = [
    ("先备份再整理桌面",["backup","file_manager"]),
    ("整理桌面，不要备份",["file_manager"]),
    ("只找昨天写的实验报告，别备份也别解压",["find"]),
    ("游戏掉帧，先别调设置，只看一下后台占用",["processes"]),
    ("我刚才下载的安装包在哪",["project_search"]),
    ("帮我把老师发的通知整理成一份提交前检查表",["submit_pack"]),
    ("只看磁盘空间",["space"]),
    ("先查找实验报告再备份",["find","backup"]),
    ("找出昨天写的实验报告，转成 PDF，压到 5 MB 以内，按学号命名，保留原稿，不提交",
     ["dated_find","report_pdf","fit_copy","named_copy"]),
    ("找到最近两份同名的实验报告，对比正文，帮我选适合交的那一份",["dated_find","versions_diff"]),
    ("把老师的通知整理成提交清单，核对材料是否齐全，压缩到 20 MB 以内",["checked_zip"]),
    ("继续上次的华为比赛项目，找到上次没做完的事，恢复工作窗口",["projects","checkpoint"]),
]


def benchmark(catalog):
    ok = 0
    rows = []
    with TemporaryDirectory() as tmp:
        db = Journal(Path(tmp)/"sample.db")
        for goal,expected in CASES:
            session = Session.create(db,catalog,goal)
            start = time.perf_counter()
            steps = propose(session)
            elapsed = (time.perf_counter()-start)*1000
            actual = [p["tool"] for p in steps]
            valid = actual==expected
            try:
                session.plan(steps,recipe=True)
            except ValueError:
                valid = False
            ok += int(valid)
            rows.append(f"{'通过' if valid else '不符'} · {elapsed:.2f} ms · {goal} → {actual}")
    return f"本机候选与顺序 {ok}/{len(CASES)}，不执行工具，无模型费用。\n"+"\n".join(rows)


def progress(s):
    done = len(s["results"])
    n = len(s["queue"])
    rows = [f"已记录 {done} 步 · 计划剩余 {n} 步 · 已请求 {s.get('decisions',0)} 次"]
    if n:
        rows.append("当前 · "+s["queue"][0]["tool"])
    if s.get("branch"):
        rule = s["branch"]
        rows.append(("查找为空" if rule["when"]=="empty" else "步骤失败")+"时改为申请 "+rule["tool"])
    return "\n".join(rows)
