"""Local checks shared by generated, manual and resumed plans. No authority to run tools."""
from copy import deepcopy
import re

from ..assistant.exchange import CUES, OUTPUT_TYPE

NAMES = {
    **CUES,
    "backup":r"备份|留个副本", "file_manager":r"整理|分类|归类|收拾|重命名|移动文件",
    "extract":r"解压", "pack":r"打包|压缩成", "tune":r"调优|调设置|调画质|调整设置|改设置|优化",
    "download":r"下载(?!文件夹|目录|的|记录)", "vision":r"截图|截屏|看屏",
    "find":r"查找|找到|找出|找文件|只找|搜文件", "network":r"联网|上网",
    "report_pdf":r"(?i:(?<!旋)转(?:换)?(?:成|为)?\s*pdf)", "fit_copy":r"压缩|压到",
    "named_copy":r"按学号命名|改名|重命名", "versions_diff":r"对比正文|比较版本",
    "restore":r"还原|恢复备份", "translate":r"翻译", "word":r"排版",
}
NEG = re.compile(r"(?:不需要|不要|不用|禁止|无需|不许|(?<!分)别|不再|不允许|跳过|取消|不做|不进行|不)(?:分别|帮我|自动|再|做|去|进行|先|要|给我|任何|\s){0,4}$")
OK = {"ok","confirmed"}


def intent(state):
    text = "，".join([state["goal"],*state.get("notes",[])])
    denied = set(state["denied"])
    order = {}
    positive_backup = False
    for k,pat in NAMES.items():
        for match in re.finditer(pat,text):
            before = text[max(0,match.start()-18):match.start()]
            if NEG.search(before):
                denied.add(k)
                order.pop(k,None)
            else:
                if k=="backup":
                    positive_backup = True
                if k not in denied:
                    order[k] = match.start()
    if "word" in denied:
        denied.add("word_layout")
    if "fit_copy" in denied or "report_pdf" in denied:
        denied.add("compact_pdf")
    if "find" in denied:
        denied.add("dated_find")
    if "pack" in denied or "fit_copy" in denied:
        denied.add("checked_zip")
    if "backup" in denied:
        denied.update(["saves","migration"])
    if "tune" in denied:
        denied.update(["trial","game_config","settings"])
    if "network" in denied:
        denied.update(["webdesk","browser","download","game_online","vision","installer","game_news"])
    only = re.findall(r"只(?:要|需要)?(?:看|查|检查|找|读)([^。，,；\n]*)",text)
    scope = None
    if only:
        phrase = only[-1]
        if re.search("后台|进程",phrase):
            scope = {"processes"}
        elif re.search("文件|报告|文档|安装包|论文|作业",phrase):
            scope = {"find","recover","project_search"}
        elif re.search("磁盘|硬盘|空间",phrase):
            scope = {"space"}
    prerequisite = bool(re.search(r"(?:先|提前|首先|之前|前先)(?:进行|做|给我|帮我|完整|自动|一份|\s){0,3}备份|备份.{0,9}(?:后|再|然后)",text))
    if "backup" in order and "file_manager" in order:
        prerequisite |= order["backup"] < order["file_manager"] and "再" in text
    if not positive_backup:
        prerequisite = False
    return text,denied,scope,prerequisite,order


def blocked(state,item):
    text,denied,scope,_,_ = intent(state)
    key = item["tool"]
    action = item["args"].get("action")
    from .capabilities import effect
    if any(r.get("status")=="denied" and r.get("step") and effect(r["step"])==effect(item)
           for r in state.get("results",())):
        return True
    if key=="dated_find" and scope and "find" in scope and key not in denied:
        return False
    if key in denied or scope is not None and key not in scope:
        return True
    if key=="archives" and (action in denied or action=="nested" and "extract" in denied):
        return True
    if key=="submit_pack" and "pack" in denied:
        return True
    return False


def check(state,item,prior=()):
    if blocked(state,item):
        raise ValueError("此步骤与用户的范围或禁止条件冲突。")
    if item["tool"]=="file_manager" and intent(state)[3]:
        if not (any(r["tool"]=="backup" and r["status"] in OK for r in state["results"])
                or any(p["tool"]=="backup" for p in prior)):
            raise ValueError("用户要求先备份。请先完成并核对备份范围。")


def verify_backup(state):
    from ..assistant.outputs import verified_files
    if not intent(state)[3]:
        return
    for row in reversed(state["results"]):
        if row["tool"]=="backup" and row["status"] in OK:
            if not row["receipt"].get("files"):
                raise ValueError("没有可验证的备份文件，请重新备份。")
            verified_files(row["receipt"])
            return
    raise ValueError("缺少已完成的备份。")


def extras(state):
    from ..assistant.tasks import step
    text,_,scope,_,_ = intent(state)
    for target,pattern in [
        ("projects",r"继续.{0,20}项目|项目工作空间|项目进度|回到项目"),
        ("daily_lab",r"压缩(?:图片|视频|PDF)|(?:图片|视频|PDF)压缩|图片限体积|可检索\s*PDF|扫描件增强|打印预检|照片查重|相似照片|编码修复|改名副本"),
        ("clip_lab",r"剪贴板.{0,4}(拼接|整理|去重)|截图转表格"),
        ("system_lab",r"长帧对齐|帧时间对齐|掉帧对齐|资源趋势|故障复现|后台归因|崩溃事件"),
        ("app_lab",r"分析依赖|项目环境|配置迁移|场景模式"),
        ("studio",r"编辑流程|自动化流程|流程编辑|流程评测")]:
        if re.search(pattern,text,re.I):
            yield step(target,why="按目标打开专项窗口，操作前再核对参数")
    if scope=={"processes"} or re.search(r"(?:看|查).{0,5}后台占用",text):
        yield step("processes",{"sort":"memory" if "内存" in text else "cpu"})
    if scope=={"space"}:
        yield step("space")
    if re.search("安装包在哪|下载的.*在哪|近期下载|最近下载",text):
        yield step("project_search",why="查找授权范围中近期下载的文件")
    if re.search("提交前|材料清单|提交材料|检查表",text):
        yield step("submit_pack",why="先从通知提取材料要求，核对缺项")
    if re.search("查找|找到|找出|只找|找一下|帮我找|寻找",text):
        found = re.search("实验报告|报告|论文|作业|文档|简历|课件",text)
        quoted = re.search(r"[“「《]([^”」》]{1,80})[”」》]",text)
        if quoted or found:
            yield step("find",{"keyword":quoted[1] if quoted else found[0]},why="在所选目录按名称查找")
    if "打包" in text and "提交" not in text:
        yield step("archives",{"action":"pack"})


def clarify(state):
    text,denied,_,first,_ = intent(state)
    if first and "backup" in denied:
        return "先备份和限制备份的要求同时存在，请说明需要备份与排除的文件，或新建目标。"
    if re.search("文件|查找|报告|帮我找",text):
        return "提供一个文件名片段即可，例如「数据库实验」。目录稍后在本机选择。"
    if re.search("卡|崩溃|闪退|出错",text):
        return "哪个应用出了问题？请补充软件名和最近一次出现问题的场景。"
    return "希望得到什么结果？请补充目标对象和允许的操作。"


def arrange(session,items):
    s = session.s
    text,_,scope,first,order = intent(s)
    tools = session.catalog.tools
    filtered = [p for p in items if p["tool"] in tools and not blocked(s,p)]
    if scope=={"find","recover","project_search"} and any(p["tool"]=="find" for p in filtered):
        filtered = [p for p in filtered if p["tool"]!="recover"]
    if first and any(p["tool"]=="file_manager" for p in filtered):
        if not any(p["tool"]=="backup" for p in filtered) and not any(
                r["tool"]=="backup" and r["status"] in OK for r in s["results"]):
            filtered = [p for p in filtered if p["tool"]!="file_manager"]
    if not any(p["source"] for p in filtered):
        if re.search("然后|接着|再|之后",text):
            filtered.sort(key=lambda p: order.get(p["args"].get("action",p["tool"]),len(text)+1))
        if first:
            keys = [p["tool"] for p in filtered]
            if "file_manager" in keys and "backup" in keys and keys.index("backup")>keys.index("file_manager"):
                filtered.insert(keys.index("file_manager"),filtered.pop(keys.index("backup")))
    return filtered


def without(session,index):
    """Remove one pending node and descendants, rebase absolute file references."""
    session.require("review","paused")
    s = session.s
    count = len(s["results"])
    if not 0<=index<len(s["queue"]):
        raise ValueError("编号无效。")
    from .objectives import parse
    goals = parse(s)
    drop_join = goals and goals.joins and s["queue"][index]["tool"] in {
        p["tool"] for p in goals.nodes[:-1]}
    remaining,remap = [],{}
    for i,item in enumerate(deepcopy(s["queue"]),1):
        source = item["source"]
        if (drop_join and item["tool"]=="manifest" or any(
                n>count and n not in remap for n in s.get("repair_links",{}).get(str(i+count),[]))):
            continue
        if i==index+1 or source>count and source not in remap:
            continue
        item["source"] = remap.get(source,source)
        try:
            session.validate(item,planned=remaining)
        except ValueError:
            if item["tool"]=="file_manager" and intent(s)[3]:
                continue
            raise
        remaining.append(item)
        remap[i+count] = count+len(remaining)
    return remaining


def evidence_issue(row):
    """Local-only check shared by the review screen and the final decision."""
    from ..assistant.outputs import verified_files
    if row["tool"] in {"find", "dated_find", "locate_game"} and row["metrics"].get("count") == 0:
        return "未找到目标"
    if row["receipt"].get("files"):
        try:
            if row["tool"] in ("cross_check","cross_tables"):
                from .reconcile import verify_receipt
                verify_receipt(row["receipt"],tables_only=row["tool"]=="cross_tables")
            else:
                verified_files(row["receipt"])
        except (ValueError, OSError, KeyError, TypeError, IndexError, ImportError):
            return "输出已变更或无法核验"
    elif ((row["tool"] in OUTPUT_TYPE and row["tool"]!="webdesk") or
          row["tool"] in {"cross_check","cross_tables", "backup", "restore", "compact_pdf", "fit_copy", "report_pdf", "checked_zip", "named_copy"}):
        return "缺少可校验的文件清单"
    return ""


def finish_issue(state, refs):
    rows = [r for r in state["results"] if r["id"] in refs]
    text, denied, _, first, requested = intent(state)
    needs_brief = False
    for match in re.finditer("简报",text):
        needs_brief = not NEG.search(text[max(0,match.start()-18):match.start()])
    if ("cross_check" in requested or needs_brief) and any(
            r["tool"]=="cross_tables" and r["status"] in OK for r in state["results"]) and not any(
            r["tool"]=="cross_check" and r["status"] in OK for r in rows):
        return "当前只有三表预核对，缺少多源核对及通知简报的交付证据。"
    if first and "file_manager" in requested:
        # A later backup cannot establish that a previous operation was protected.
        if not any(b["tool"] == "backup" and b["id"] < m["id"]
                   for m in rows if m["tool"] == "file_manager" for b in rows):
            return "先备份再整理的两步证据尚不完整。请核对剩余步骤。"
    from .objectives import missing
    if issue := missing(state, rows):
        return issue
    for row in rows:
        if issue := evidence_issue(row):
            return f"结果 #{row['id']} {issue}。请核对实际结果，补充说明或重新安排步骤。"
    if ("backup" not in denied and "find" in requested and "backup" in requested
            and re.search(r"(?:查找|找到|找出|搜文件).{0,60}?(?:再|然后|后|接着)备份", text)):
        searches = {r["id"] for r in rows if r["tool"] in {"find","dated_find"}}
        if not any(r["tool"] == "backup" and r["step"]["source"] in searches for r in rows):
            return "需要引用查找记录和使用其候选生成的备份。请核对剩余步骤。"
    return ""


def summary(session, *, issues=None):
    s = session.s
    text,denied,scope,first,order = intent(s)
    lines = ["限制 · "+("、".join(sorted(denied)) or "无明确禁用工具")]
    if scope:
        lines.append("限于 "+"、".join(sorted(scope)))
    if first:
        lines.append("整理前须先备份，并人工核实覆盖范围。")
    from .objectives import describe
    if report := describe(s):
        lines.append(report)
    valid = set()
    for row in s["results"]:
        reason = row["status"]
        if reason in OK:
            if issue := evidence_issue(row):
                if issues is not None:
                    issues[row["id"]] = issue
                reason = issue + "，请复核"
            else:
                valid.add(row["tool"])
        lines.append(f"#{row['id']} {row['tool']} · {reason}")
    for i,item in enumerate(s["queue"],len(s["results"])+1):
        dep = f" ← #{item['source']}" if item["source"] else ""
        lines.append(f"#{i} {item['tool']}{dep} · 待批准")
    from .planning import propose
    expected = {p["tool"] for p in propose(session)}
    expected.update(p["tool"] for p in s["queue"])
    expected.update(r["tool"] for r in s["results"] if r["status"]!="denied")
    missing = sorted(expected-valid)
    lines.append("待核对目标 · "+("、".join(missing) or "请确认实际效果，步骤成功不保证原目标完成"))
    return "\n".join(lines)


def compare(session,steps):
    from ..assistant.catalog import MODES
    rows = []
    for n,p in enumerate(steps,len(session.s["results"])+1):
        tool = session.catalog.tools[p["tool"]]
        times = [r["elapsed_ms"] for r in session.s["results"] if r["tool"]==tool.key and "elapsed_ms" in r]
        cost = f"历史均值 {sum(times)//len(times)} ms" if times else "暂无耗时"
        dep = f" ← #{p['source']}" if p["source"] else ""
        rows.append(f"{n}. {tool.title}{dep} · {MODES[tool.mode]} · {cost} {p['args']} · {p['why']}")
    return "\n".join(rows)


def plan_delta(session, old, new):
    """Compare pending operations by lineage, independent of renumbering or prose."""
    from collections import Counter
    import json

    start = len(session.s["results"])+1

    def lineage(items):
        keys, counts = {}, Counter()
        for n,p in enumerate(items,start):
            parent = keys.get(p["source"],p["source"])
            key = (p["tool"],json.dumps(p["args"],sort_keys=True),parent)
            counts[key] += 1
            keys[n] = (key,counts[key])
        return keys

    before,after = lineage(old),lineage(new)
    lookup = {key:n for n,key in before.items()}
    remaining = set(before)-{lookup[key] for key in after.values() if key in lookup}
    lines = ["待办变化 · 仅比较工具、参数和来源，仍须核对实际输入"]
    for n,key in after.items():
        tool,args,parent = key[0]
        title = session.catalog.tools[tool].title
        if key in lookup:
            prev = lookup[key]
            label = "保留" if prev==n else f"调序自 #{prev}"
        else:
            prev = next((i for i in sorted(remaining) if before[i][0][0]==tool),None)
            if prev is None:
                label = "新增"
            else:
                remaining.remove(prev)
                _,prior,source = before[prev][0]
                changes = []
                if prior!=args:
                    changes.append("参数变化")
                if source!=parent:
                    changes.append("来源或上游变化")
                label = f"原 #{prev} · "+("、".join(changes) or "重复项调整")
        lines.append(f"#{n} {title} · {label}")
    for i in sorted(remaining):
        lines.append(f"移除原 #{i} "+session.catalog.tools[before[i][0][0]].title)
    return "\n".join(lines)
