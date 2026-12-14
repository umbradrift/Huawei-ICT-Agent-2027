"""Conservative goal templates. No planner/model calls and no file access here."""
from dataclasses import dataclass, field
from decimal import Decimal
import re

from ..assistant.tasks import step, COMPLETE
from ..assistant.exchange import requests, OUTPUT_TYPE
from ..assistant.outputs import LIMIT
from .delivery import COPY_TOOLS
from .intent import intent, blocked

SIZE = re.compile(r"(?<![\d.])(\d{1,10}(?:\.\d{1,6})?)\s*(KiB|MiB|MB|KB|兆)(?![A-Za-z])", re.I)
UNITS = {"kb":1000,"mb":1000000,"kib":1024,"mib":1048576,"兆":1048576}
DOC = r"实验报告|课程报告|报告|论文|作业|文档|简历|课件"
PDF = r"(?<!旋)(?:转(?:换)?(?:成|为)?|另存为|导出(?:成|为)?)\s*PDF"
COMPARE = r"(?:对比|比较|比对).{0,8}(?:正文|版本|差异|内容)|版本差异"


@dataclass
class Goals:
    nodes: list = field(default_factory=list)
    limits: list = field(default_factory=list)
    questions: list = field(default_factory=list)
    review: list = field(default_factory=list)
    joins: dict = field(default_factory=dict)

    def add(self, key, why, args=None, linked=False):
        self.nodes.append(step(key, args, len(self.nodes) if linked else 0, why))


def size(text):
    values = {int(Decimal(m[1])*UNITS[m[2].lower()]) for m in SIZE.finditer(text)}
    if len(values) > 1:
        raise ValueError("出现多个体积限制，请单独补充本次最终上限。")
    if not values:
        return None
    value = values.pop()
    if not 1024 <= value <= LIMIT:
        raise ValueError("请把目标大小设在 1024 字节至 128 MiB 之间。")
    return value


def parse(state):
    text, denied, scope, _, _ = intent(state)
    doc = re.search(DOC, text)
    query = re.search(r"[“「《]([^”」》]{1,80})[”」》]", text)
    find = re.search(r"找出|查找|找到|帮我找|寻找|搜一下", text)
    compare = re.search(COMPARE, text)
    pdf = re.search(PDF, text, re.I)
    name = re.search(r"按学号(?:重)?命名|学号作为文件名|用学号(?:改名|命名)", text)
    project = re.search(r"(继续|接着|回到).{0,24}项目",text) and re.search(r"恢复.{0,6}(?:窗口|现场|布局)",text)
    pack = re.search(r"提交清单|材料(?:清单|是否齐全|齐全|检查)|必交材料", text) and re.search(r"打包|压缩|ZIP",text,re.I)
    if not (pdf or compare or project or pack or name):
        chain = requests(state,text)
        if (3<=len(chain)<=13 and chain[-1]["tool"]=="manifest"
                and re.search(r"(?:汇合|汇集|汇总以上|合在一起|一并为)(?:以上|这些|全部|所有|两份|各份)?(?:结果|副本|输出|成果)",text)
                and all(p["tool"] in OUTPUT_TYPE and p["tool"]!="webdesk" and not p["source"]
                        for p in chain[:-1])):
            parents = list(range(1,len(chain)))
            chain[-1].update(source=0,why="汇合前面各项的输出，核对来源编号后生成校验清单")
            g = Goals(nodes=chain,joins={len(chain):parents})
            if re.search("备份|打包|翻译|上传|提交到|发送|发给|打印|删除|同步|移动文件|水印",text):
                g.review.append("还有其他要求，请逐项核对原文")
            return g
        if len(chain)>=2 and all(item["source"] for item in chain[1:]):
            g = Goals(nodes=chain)
            if re.search("备份|打包|翻译|上传|提交到|发给|打印|删除|同步|移动文件",text):
                return None
            if "webdesk" in {item["tool"] for item in chain}:
                g.limits.append("仅在本人批准后访问指定公开网页，手动导出摘录。")
            return g
        return None
    g = Goals()
    if re.search(r"保留原|不覆盖|不改原",text):
        g.limits.append("保留原件，仅生成副本")
    if re.search(r"(?:不要|不|别|禁止)(?:自动)?(?:上传|提交|发送)",text):
        g.limits.append("不外发、不提交")
    if "network" in denied:
        g.limits.append("仅本机处理")
    if scope and not compare:
        g.questions.append("只读范围与复合要求需核对，请明确允许的步骤。")
    try:
        maximum = size(next((part for part in reversed([state["goal"],*state.get("notes",[])])
                             if SIZE.search(part)), ""))
    except ValueError as exc:
        g.questions.append(str(exc))
        maximum = None
    if re.search(r"备份|翻译|解压|发邮件|盖章|签名|水印|发给|合并|删除|打印|同步|发到|上传到|提交到",text):
        g.review.append("还有其他要求，请逐项核对原文")
    if project and (pdf or compare or name or pack):
        g.questions.append("请先恢复项目，再从该项目选择要处理的文档。")
    if project:
        g.add("projects","查看项目进度、关联任务和未完成项")
        g.add("checkpoint","核对项目现场，再选择要恢复的文件和窗口")
    if find and (compare or pdf or name):
        if not (doc or query):
            g.questions.append("请补充要查找的文档名称，例如「实验报告」。")
        else:
            date = re.search("昨天|前天|今天", text)
            g.add("dated_find","在授权目录内按修改时间排序，手动选择候选",
                  {"keyword":query[1] if query else doc[0], "period":date[0] if date else "不限"})
    if compare:
        g.add("versions_diff","比较候选正文。最近修改时间不能证明定稿",
              linked=bool(g.nodes and g.nodes[-1]["tool"]=="dated_find"))
        if re.search("帮我选|适合|定稿",text):
            g.limits.append("差异由本人核对并决定定稿")
        if pdf or name:
            g.questions.append("请先单独比对并选定版本，再为定稿创建转换任务。")
    if pdf:
        if re.search("保留.{0,3}(?:排版|格式|图片|图表)|原样|版式不变",text):
            g.questions.append("正文转换无法保留版式或图片，请选择原软件导出，或另建正文重排任务。")
        g.add("report_pdf","提取 TXT、MD 或 DOCX 正文重排为 PDF，不保留原版式和图表",
              linked=bool(g.nodes and g.nodes[-1]["tool"]=="dated_find"))
    if pack:
        if pdf or compare:
            g.questions.append("请先完成文档处理，再单独核对要加入压缩包的文件。")
        g.add("checked_zip","本机确认清单后检查缺项、体积和包内字节",
              {"maximum":maximum or 20*1048576})
        if maximum is None:
            g.limits.append("压缩包默认上限 20 MiB，可补充修改")
    elif maximum and (pdf or name):
        g.add("fit_copy","核验大小，必要时尝试压缩，超限停止",
              {"maximum":maximum},linked=bool(g.nodes))
    elif re.search("压到|压缩|控制在",text) and pdf:
        g.questions.append("请补充明确上限，例如 5 MB。")
    if name:
        g.add("named_copy","执行时在本机填写学号，保留扩展名",{"rule":"学号"},linked=bool(g.nodes))
    if maximum and not (pack or pdf or name):
        g.review.append("体积要求未匹配对应输出，请核对。")
    if maximum:
        g.limits.append(f"体积上限 {maximum} 字节")
    # Never treat an unknown explicit follow-up as covered by the first match.
    for part in re.split(r"[，,。；;\n]|然后|接着|并且", text):
        if (re.match(r"^\s*(?:再|并|还要|顺便|同时|另外|最后)",part)
                and not re.search(PDF+"|"+COMPARE+"|压缩|压到|按学号|恢复工作|核对材料",part,re.I)):
            g.review.append("附加要求未自动覆盖，请核对 "+part.strip()[:60])
    for node in g.nodes:
        if blocked(state, node):
            g.questions.append(f"步骤 {node['tool']} 与禁用范围或拒绝记录冲突，请核对。")
    return g


def match(goals, rows):
    """Match in dependency order, including actual source IDs, not just tool names."""
    found = {}

    def invalidate(*roots):
        # Node numbers are topological, but an adjacent node can be unrelated.
        affected = set(roots)
        for child,node in enumerate(goals.nodes,1):
            if node["source"] in affected or affected.intersection(goals.joins.get(child,())):
                affected.add(child)
        for child in affected:
            found.pop(child,None)

    for row in rows:
        if row["status"] not in COMPLETE:
            continue
        current = row["step"]
        if current["tool"] == "compact_pdf" and row["receipt"].get("files"):
            for idx,(pdf,fit) in enumerate(zip(goals.nodes,goals.nodes[1:]),1):
                if (pdf["tool"] == "report_pdf" and fit["tool"] == "fit_copy"
                        and current["args"] == fit["args"]
                        and current["source"] == found.get(pdf["source"], 0 if not pdf["source"] else -1)):
                    invalidate(idx,idx+1)
                    found[idx] = found[idx+1] = row["id"]
                    break
            continue
        for idx, target in enumerate(goals.nodes, 1):
            if (current["tool"] != target["tool"] or current["args"] != target["args"]
                    or current["source"] != found.get(target["source"], 0 if not target["source"] else -1)):
                continue
            if idx in goals.joins and row.get("sources")!=[found.get(p) for p in goals.joins[idx]]:
                continue
            if (row["tool"] in COPY_TOOLS or row["tool"] in OUTPUT_TYPE) and not row["receipt"].get("files"):
                continue
            if row["tool"] == "dated_find" and not row["metrics"].get("count"):
                continue
            if row["tool"] == "versions_diff" and row["status"] != "confirmed":
                continue
            if row["tool"] == "checkpoint" and 1 not in found:
                continue
            invalidate(idx)
            found[idx] = row["id"]
            break
    return found


def remaining(session, goals):
    if goals.questions:
        return []
    s = session.s
    seen = match(goals, s["results"])
    for idx, node in enumerate(goals.nodes, 1):
        src = node["source"]
        if idx not in seen and src in seen and not session.file_count(s["results"][seen[src]-1]):
            del seen[src]
    plan = []
    for idx, node in enumerate(goals.nodes, 1):
        if idx not in seen:
            plan.append({**node, "source":seen.get(node["source"], 0)})
            seen[idx] = len(s["results"]) + len(plan)
    return plan


def compact_option(session, items):
    """Replace adjacent export and size check, preserving every downstream edge."""
    from copy import deepcopy
    for i,(pdf,fit) in enumerate(zip(items,items[1:])):
        number = len(session.s["results"])+i+1
        if (pdf["tool"] != "report_pdf" or fit["tool"] != "fit_copy" or
                fit["source"] != number or any(p["source"] == number for p in items[i+2:])):
            continue
        fused = step("compact_pdf",dict(fit["args"]),pdf["source"],"只保留符合体积限制的 PDF")
        if blocked(session.s,fused):
            return []
        plan = deepcopy(items[:i]+[fused]+items[i+2:])
        for node in plan[i+1:]:
            if node["source"] > number:
                node["source"] -= 1
        return plan
    return []


def describe(s):
    g = parse(s)
    if not g:
        return ""
    found = match(g, s["results"])
    lines = ["目标核对 · " + str(len(found)) + "/" + str(len(g.nodes))]
    for i, node in enumerate(g.nodes,1):
        depends = f" ← 目标 {node['source']}" if node["source"] else ""
        if i in g.joins:
            depends = " ← 汇合目标 "+"、".join(map(str,g.joins[i]))
        label = f"已记录 #{found[i]}" if i in found else "待核对"
        lines.append(f"{i}. {label}{depends} · {node['why']}")
    lines.extend("限制 · "+v for v in g.limits)
    lines.extend("请确认 · "+v for v in g.questions + g.review)
    return "\n".join(lines)


def planned_joins(s,items):
    """Map pending result IDs to their expected parent IDs for preview and pruning."""
    if not any(item["tool"]=="manifest" for item in items) and not s.get("repair_links"):
        return {}
    goals = parse(s)
    links = {}
    seen = match(goals,s["results"]) if goals and goals.joins else {}
    for n,item in enumerate(items,len(s["results"])+1):
        if goals and goals.joins:
            for idx,node in enumerate(goals.nodes,1):
                if node["tool"]==item["tool"] and not item["source"]:
                    parents = goals.joins.get(idx)
                    if parents and all(parent in seen for parent in parents):
                        links[n] = [seen[parent] for parent in parents]
                    seen[idx] = n
        if items==s["queue"] and str(n) in s.get("repair_links",{}):
            links[n] = s["repair_links"][str(n)]
    return links


def join_suggestion(s,item):
    """Bind to actual result IDs, including partial plans and replacement branches."""
    if item["tool"]!="manifest":
        return []
    goals = parse(s)
    if not goals or not goals.joins:
        return []
    found = match(goals,s["results"])
    parents = goals.joins[len(goals.nodes)]
    if item["source"] or not all(p in found for p in parents):
        raise ValueError("目标要求汇合全部结果，请先完成各项副本并重新拆解。")
    return [found[p] for p in parents]


def local_evidence(s):
    g = parse(s)
    if not g or g.questions or g.review or s["state"] != "ready" or s["queue"]:
        return []
    found = match(g, s["results"])
    return sorted(set(found.values())) if len(found) == len(g.nodes) else []


def missing(s, rows):
    g = parse(s)
    if not g:
        return ""
    if g.questions or g.review:
        return (g.questions + g.review)[0]
    found = match(g, rows)
    gaps = [n["why"] for i,n in enumerate(g.nodes,1) if i not in found]
    return "仍缺少完成证据 · " + "、".join(gaps) if gaps else ""
