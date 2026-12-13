"""Reusable plans carry structure and public options, never live file or window grants."""
from collections import Counter
from dataclasses import replace
from pathlib import Path

from ..assistant.outputs import inputs, publish, verified_files
from ..assistant.tasks import step, short
from ..file_insights import MIB
from ..study.library import deadlines
from ..study.office import DOCS, read_text, word


def bundle(ctx, keyword):
    paths = tuple(p for p in ctx.inputs if Path(p).suffix.lower() in DOCS)
    docs = inputs(replace(ctx,inputs=paths),DOCS,limit=32*MIB)
    paragraphs, tasks = [], []
    size = 0
    for name,data in docs.items():
        ctx.check()
        lines = read_text(name,data).splitlines()
        hits = [line.strip() for line in lines if keyword.casefold() in line.casefold()]
        if not hits:
            continue
        size += sum(map(len,hits))
        if size>80000 or len(paragraphs)+len(hits)>1500:
            raise ValueError("命中内容太多，请缩小资料范围或细化关键词。")
        paragraphs.extend(["## "+name,*hits])
        tasks.extend(f"{due} {'（年份待核对）' if inferred else ''} {name} · {line}"
                     for due,line,inferred in deadlines("\n".join(lines)))
    if not paragraphs:
        raise ValueError("所选资料中没有找到关键词。")
    ctx.check()
    text = "\n".join(["# 资料摘录 · "+keyword,*paragraphs])
    todo = "\n".join(tasks) or "未找到明确的日期与作业线索。"
    draft = "待核对摘录，保存到记忆前请检查来源与隐私。\n"+text[:1500]
    files = {"资料摘录.docx":word("notes.md",text.encode(),"课程报告",toc=False),
             "待办候选.txt":todo.encode(),"记忆草稿.txt":draft.encode()}
    return publish(ctx,files,f"已生成资料摘录和两份草稿，跳过非文档 {len(ctx.inputs)-len(paths)} 项。")


def recipe(keyword):
    return [step("archives",{"action":"extract"}),step("word_bundle",{"keyword":keyword},source=1),
            step("courses",source=2,why="核对输出中的待办候选，选择需要加入课程的事项"),
            step("memories",source=2,why="复核记忆草稿，只保存获准内容")]


def outline(session):
    state = session.s
    session.require("ready","review","done","paused","ask")
    if any(r["status"] not in ("ok","confirmed") for r in state["results"]):
        raise ValueError("只支持已成功或尚在预览的步骤。")
    items = [r["step"] for r in state["results"]]+state["queue"]
    if not items:
        raise ValueError("任务里没有可复用步骤。")
    result = []
    for item in items:
        tool = session.catalog.require(item["tool"],item["args"])
        args = {k:v if isinstance(tool.args[k],(tuple,list)) else None for k,v in item["args"].items()}
        result.append(step(tool.key,args,item["source"],"从模板重新核对"))
    return result


def instantiate(catalog, items, ask):
    plan = []
    for item in items:
        tool = catalog.tools[item["tool"]]
        args = {key:ask(tool.title,key,spec) if isinstance(spec,str) else item["args"][key]
                for key,spec in tool.args.items()}
        tool.validate(args)
        plan.append(step(tool.key,args,item["source"],"本次重新核对"))
    return plan


def habits(db, catalog):
    counts = Counter()
    for key,_,state,_ in db.recent():
        if state!="done":
            continue
        seen = set()
        for r in db.load(key)["results"]:
            tool = catalog.tools.get(r["tool"])
            if tool and r["status"] in ("ok","confirmed") and all(isinstance(v,tuple) for v in tool.args.values()):
                args = r["step"]["args"]
                tool.validate(args)
                seen.add((tool.key,tuple(sorted(args.items()))))
        counts.update(sorted(seen))
    return [(step(key,dict(args)),n) for (key,args),n in counts.most_common() if n>=2]


def evidence(session, check):
    lines, eligible, passed = [], [], 0
    for r in session.s["results"]:
        check()
        n,receipt = r["id"],r["receipt"]
        reason = "需人工核对 · "+r["status"]
        if r["status"]=="ok" and receipt.get("files"):
            try:
                files = verified_files(receipt)
            except (ValueError,OSError,KeyError) as exc:
                reason = "文件缺失或变化 · "+str(exc)
            else:
                eligible.insert(0,n)
                passed += 1
                reason = f"已复核 {len(files)} 个输出的目录、清单和哈希"
        elif r["status"]=="ok" and receipt.get("window"):
            from ..assistant.machine import window_id, windows
            from .environment import bounds
            try:
                row = next((row for row in windows() if window_id(row[0])==receipt["window"]),None)
                if not row or "rect" in receipt and list(bounds(row))!=receipt["rect"]:
                    raise ValueError("未匹配原窗口或窗口布局已改变。")
            except (ValueError,OSError) as exc:
                reason = "无法复核窗口 · "+str(exc)
            else:
                passed += 1
                reason = "窗口身份和位置已核对" if "rect" in receipt else "已确认原启动窗口仍在"
        lines.append(f"#{n} {r['tool']} · {reason}")
    if not lines or passed!=len(lines) or session.s["queue"] or session.s["state"] not in ("ready","done"):
        lines.insert(0,"尚不能自动验收全部步骤。")
    else:
        lines.insert(0,"本次可验证状态全部通过。内容质量和任务目标仍需核对。")
    return "\n".join(lines),eligible


def rollback(session, expected, check, *, confirmed=False):
    session.require("ready","review","paused","done","cancelled")
    required = [r["id"] for r in reversed(session.s["results"]) if r["status"]=="ok" and r["receipt"].get("files")]
    if confirmed is not True or not required or expected!=required or evidence(session,check)[1]!=required:
        raise ValueError("预检失败，未撤回。请逐项核对文件。")
    log = []
    try:
        for n in required:
            check()
            location = session.undo(n)
            log.append(f"#{n} → {location}")
    except Exception as exc:
        raise ValueError("\n".join(["已停止，请核对任务历史与已移动目录。",*log,str(exc)])) from exc
    return "\n".join(log)


def status(session):
    s = session.s
    lines = [s["goal"],"状态 "+s["state"]]
    lines.extend(f"#{r['id']} · {r['tool']} · {r['status']} · {r['fact']}" for r in s["results"])
    lines.extend(str(s[k]) for k in ("question","error","pending","answer") if s.get(k))
    if s["queue"]:
        lines.append("下一步待核对 · "+s["queue"][0]["tool"]+" · "+s["queue"][0]["why"])
    if s["state"] in ("verify","running"):
        lines.append("先等待执行结束，若中断须在任务中心记录实际交接结果，不自动重试。")
    return "\n".join(lines)


def resume(session, note):
    session.require("paused")
    if note.strip():
        session.change("takeover",notes=session.s["notes"]+[short(note,600)])
    session.resume()


def read_draft(ctx, receipt, key):
    name = {"courses":"待办候选.txt","memories":"记忆草稿.txt"}[key]
    path = Path(receipt["root"])/name
    if path not in verified_files(receipt):
        raise ValueError("缺少所需草稿。")
    source = replace(ctx,inputs=(path,),hashes={path:receipt["files"][name]})
    return inputs(source,{".txt"},1,4*MIB)[name].decode("utf8")


def present(panel, key, draft):
    if key=="memories":
        panel.write(title="资料摘录",detail=draft)
        return
    from ..assistant.panel import select_one
    import re
    rows = [m.groups() for line in draft.splitlines()
            if (m:=re.fullmatch(r"(\d{4}-\d\d-\d\d(?: \d\d:\d\d)?) (.+)",line))]
    while rows:
        n = select_one(panel.w,"选择要核对的待办，取消结束",[f"{d}  {t}" for d,t in rows])
        if n is None:
            break
        due,title = rows.pop(n)
        panel.add_task(due=due,title=title[:300])
