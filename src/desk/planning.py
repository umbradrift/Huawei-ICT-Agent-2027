"""Local specialist policies propose work. Only the task center executes it."""
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from functools import lru_cache
import math
import re

# Shared concept axes for colloquial goals and tool cards.
CONCEPTS = (
    (r"文件夹.*整理|收拾.*桌面|归类|重名|重复.*删","file_manager"),
    (r"找不到|不见了|昨天写|忘了.*放哪","find recover"),
    (r"弹窗|看不懂.*(图|提示)|屏幕上|报错什么意思","vision ocr"),
    (r"接着|接上次|继续.*项目|恢复工作","takeover workspace"),
    (r"课前|提醒我|交作业|作业.*交|交.*报告","agenda courses"),
    (r"卡顿|一卡一|掉帧|不流畅|帧数低","performance trial processes"),
    (r"没声音|听不见|没声了","audio"),
    (r"旧电脑|换电脑|换机|搬到新电脑","migration compare_inventory"),
    (r"闪退|玩不了|崩溃","game_crash diagnose"),
    (r"变慢|越来越慢|又卡了|运行慢","health processes"),
    (r"更新后|更新之后|版本变","game_patch tracking"),
    (r"没空间|盘满|爆红|空间不足","space disk_manager"),
    (r"交.*材料|整理.*资料|资料.*摘录","compose word_bundle"),
    (r"免打扰|别.*弹出|勿扰","settings"),
    (r"备份|留个副本|存一份","backup"),
)


@lru_cache(maxsize=512)
def vector(text, key=""):
    values = Counter(text[i:i+2] for i in range(len(text)-1))
    for n,(pattern,keys) in enumerate(CONCEPTS):
        matched = key in keys.split() if key else re.search(pattern,text)
        if matched:
            values[n] = 12
    norm = math.sqrt(sum(v*v for v in values.values())) or 1
    return {k:v/norm for k,v in values.items()}


def relevance(query, tool):
    if not query:
        return 0
    q = vector(query)
    card = vector((tool.title+tool.aliases+" "+tool.result).casefold(),tool.key)
    return sum((180 if isinstance(k,int) else 5)*value*q.get(k,0) for k,value in card.items())


def specialists(text):
    """Independent domain planners offer ordered, typed steps to the coordinator."""
    from ..assistant.tasks import step
    def files():
        if re.search(r"压缩包|解压|zip",text,re.I):
            yield step("archives",{"action":"extract"})
        if re.search("收拾|归类|文件夹.*整理|整理.{0,10}(?:桌面|目录|文件夹)",text):
            yield step("file_manager")
        if re.search("找不到|昨天写|(?<!听)不见了",text):
            yield step("recover")
        if re.search("备份|留个副本",text):
            yield step("saves" if "存档" in text else "backup")
    def system():
        if re.search(r"变慢|越来越慢|卡顿|一卡一|掉帧|运行慢|(?<!表格)(?<!PDF)体检|负载",text,re.I):
            yield step("hardware")
            yield step("health")
            yield step("processes",{"sort":"cpu"})
        if re.search("盘满|磁盘|空间不足|没空间",text):
            yield step("space")
        if re.search("听不见|没声|麦克风",text):
            yield step("audio")
        if re.search("弹窗|屏幕上",text):
            yield step("vision")
    def game():
        if re.search("游戏|帧|显卡",text):
            if "更新" in text:
                yield step("game_patch")
            if re.search("闪退|崩溃",text):
                yield step("game_crash")
            if re.search("卡|帧|性能|流畅",text) and not re.search("长帧对齐|掉帧对齐|帧时间对齐",text):
                yield step("performance")
                yield step("tune")
                yield step("trial")
    def study():
        for pattern,key in (("录音|会议","meeting"),("邮件","mail"),("作业|课程","courses"),
                            ("排版","word"),("幻灯片|ppt","slides"),("翻译","translate")):
            if re.search(pattern,text,re.I):
                yield step(key)
    for name,fn in (("系统",system),("文件",files),("游戏",game),("办公",study)):
        for item in fn():
            item["why"] = name+"助手根据当前目标建议，请核对范围。"
            yield item


ALTERNATIVES = {"performance":"game_fit","trial":"tune","hardware":"checkup","health":"diagnose",
                "find":"file_manager","recover":"file_manager","vision":"operate","ocr":"vision",
                "word_bundle":"materials","network":"diagnose","game_patch":"game_profile"}
READS = {"hardware","health","processes","performance","trial","developer","devices","software"}


def propose(session):
    from ..assistant.tasks import step
    from .intent import arrange, extras
    s = session.s
    from .objectives import parse, remaining
    goals = parse(s)
    if goals:
        return remaining(session, goals)
    blocked = set(s["denied"]) | {r["tool"] for r in s["results"]}
    proposals = []
    if s["results"] and s["results"][-1]["status"] in ("missing","failed"):
        key = ALTERNATIVES.get(s["results"][-1]["tool"])
        if key and key not in blocked:
            proposals.append(step(key,why="上一步缺少证据或失败，改用另一条路径。"))
    goal = " ".join([s["goal"],*s["notes"][-4:]])
    from ..assistant.exchange import suggest
    direct = suggest(session,goal)
    redundant = set()
    if any(p["tool"].startswith("slides_") for p in direct):
        redundant.add("slides")
    if any(p["tool"]=="word_layout" for p in direct):
        redundant.add("word")
    for item in (*extras(s),*specialists(goal)):
        if item["tool"] in redundant:
            continue
        if item["tool"] not in blocked:
            proposals.append(item)
    proposals = arrange(session,direct+proposals)
    if (any(p["tool"]=="backup" for p in proposals)
            and re.search(r"(?:查找|找到|找出|搜文件).{0,60}?(?:再|然后|后|接着)备份", goal)):
        previous = next((r for r in reversed(s["results"]) if r["tool"] in ("find","dated_find")), None)
        if previous and previous["status"]=="ok":
            if not session.file_count(previous):
                chain = [previous["step"],step("backup",source=len(s["results"])+1,
                         why="候选需重新核对，仅备份本次选择的文件。")]
                return chain if len(s["results"])<=38 and arrange(session,chain)==chain else []
            for p in proposals:
                if p["tool"]=="backup":
                    p["source"] = previous["id"]
    if not proposals:
        for card in session.catalog.search(goal)["cards"]:
            tool = session.catalog.tools[card["id"]]
            if not tool.args and tool.key not in blocked and relevance(goal,tool)>20:
                proposals.append(step(tool.key,why="按语义匹配，请确认意图。"))
                break
    unique = {session.signature(item):item for item in reversed(arrange(session,proposals))}
    steps = list(unique.values())[::-1][:40-len(s["results"])]
    for i,p in enumerate(steps):
        if i and steps[i-1]["tool"]=="find" and p["tool"]=="backup" and re.search("找到|再备份|然后备份",goal):
            p.update(source=len(s["results"])+i,why="仅备份人工选定的查找结果，没有候选时停止。")
    return steps


def parallel(session, context, *, approved=False):
    from ..assistant.tasks import _guard, _active
    from ..assistant.catalog import Output
    from dataclasses import replace
    from datetime import datetime, timezone
    session.require("review")
    if session.s.get("branch"):
        raise ValueError("含条件分支的计划请逐步核对执行。")
    from .dependencies import batch_size, recover_batch
    batch = session.s["queue"][:batch_size(session)]
    if approved is not True or len(batch)<2 or len(batch)>4:
        raise ValueError("仅支持已核对的连续 2–4 项独立本机只读检查。")
    context.check()
    with _guard:
        session.claim()
        token = session.s["token"]
        _active.add(token)
    def work(item):
        try:
            context.check()
            return session.catalog.execute(item["tool"],item["args"],replace(context))
        except InterruptedError:
            return Output("已停止",status="stopped")
        except Exception as exc:
            return Output("本机检查失败",type(exc).__name__,status="failed")
    try:
        with ThreadPoolExecutor(max_workers=len(batch)) as pool:
            outputs = list(pool.map(work,batch))
        rows = list(session.s["results"])
        for item,out in zip(batch,outputs,strict=True):
            n = len(rows)+1
            session.private[n] = out.local
            rows.append(dict(id=n,step=item,tool=item["tool"],fact=out.fact[:1200],metrics=out.metrics,
                             receipt=out.receipt,status=out.status,at=datetime.now(timezone.utc).isoformat()))
        ok = all(out.status=="ok" for out in outputs)
        remaining = session.s["queue"][len(batch):] if ok else []
        state = "paused" if context.cancel() else "review" if remaining else "ready"
        retry = recover_batch(session,outputs) if not ok else []
        session.change("parallel",retry_tail=retry,retry_rebased=bool(retry),results=rows,queue=remaining,state=state,token="",pending="",
                       error="" if ok else ("部分检查未完成，可重试未完成项并接回后续计划。" if retry else "请重新拆解剩余目标。"))
    finally:
        with _guard:
            _active.discard(token)


def handoff(panel, session, refresh):
    """An approved publication may complete its own step once, never another task."""
    if not hasattr(panel,"publish_callback"):
        return
    token = session.s["token"]
    def receive(out):
        if session.s.get("token")!=token or session.s["state"]!="verify" or out.status!="ok":
            return
        from ..assistant.outputs import verified_files
        verified_files(out.receipt)
        session.record(out)
        panel.publish_callback = None
        refresh()
    panel.publish_callback = receive
