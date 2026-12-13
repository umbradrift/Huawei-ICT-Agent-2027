"""Repeatable desktop checks using a fresh catalog and synthetic files only."""
import argparse
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from time import perf_counter

from ..assistant.builtin import build
from ..assistant.catalog import Context
from ..assistant.outputs import verified_files
from ..assistant.runtime import decide, envelope
from ..assistant.tasks import Conflict, Journal, Session, step
from .planning import propose


def require(ok, message):
    if not ok:
        raise AssertionError(message)


def reopen(t):
    db = Journal(t.db.path)
    return Session(db, t.catalog, db.load(t.s["id"]))


def backup_roundtrip(t, sample):
    plan = propose(t)
    require([s["tool"] for s in plan] == ["find", "backup"] and plan[1]["source"] == 1,
            "查找与备份未关联")
    t.plan(plan + [step("restore", source=2)])
    root = sample.parent
    t.perform(Context(root, root=root))
    require(t.file_count(t.s["results"][0]) == 1, "没有找到唯一候选")
    t = reopen(t)
    require(not t.candidates and t.expired_searches(), "重开后未识别失效候选")
    t.refresh_searches()
    require([s["source"] for s in t.s["queue"]] == [0, 2, 3], "后续文件引用失效")
    t.perform(Context(root, root=root))
    t.perform(Context(root, inputs=(sample,), destination=root))
    t = reopen(t)
    t.perform(Context(root, destination=root))
    restored, = verified_files(t.s["results"][-1]["receipt"])
    require(restored != sample and restored.name == sample.name and
            restored.read_bytes() == SAMPLE, "还原内容与输入不一致")
    t.decide(dict(action="finish", answer="样本已还原", evidence=[2, 3, 4]))
    require(reopen(t).s["state"] == "done", "重开后未保留完成状态")
    return "重新选择候选，保存并重开备份，恢复副本与原样本逐字节一致"


def empty_search(t, sample):
    t.plan([step("find", {"keyword":"不存在的样本"}), step("backup", source=1)])
    t.perform(Context(sample.parent, root=sample.parent))
    require(not t.s["queue"] and t.s["results"][0]["metrics"]["count"] == 0, "空结果未停止后续计划")
    t.decide(dict(action="finish", answer="已找到", evidence=[1]))
    require(t.s["state"] == "ask" and not t.s["answer"], "空搜索被当成已找到")
    return "没有候选时取消后续备份，要求补充线索"


def changed_output(t, sample):
    t.plan([step("backup")])
    t.perform(Context(sample.parent, inputs=(sample,), destination=sample.parent))
    archive, = verified_files(t.s["results"][0]["receipt"])
    archive.write_bytes(b"modified sample")
    t = reopen(t)
    t.decide(dict(action="finish", answer="已备份", evidence=[1]))
    require(t.s["state"] == "ask" and "#1" in t.s["question"] and not t.s["refs"],
            "未拦截已变化的备份")
    return "重开后识别备份内容变化，停止自动结案"


def rejection(t, sample):
    t.decide(dict(action="expand", ids=["backup"]))
    t.plan([step("backup")], model=True)
    t.reject("不需要备份")
    t = reopen(t)
    try:
        t.plan([step("backup")], model=True)
    except Conflict:
        raise
    except ValueError:
        require(t.s["state"] == "ready" and not t.s["queue"] and "backup" in t.s["denied"],
                "拒绝记录未保留")
        return "拒绝后重开，重复提议未进入执行队列"
    raise AssertionError("同一操作被重复安排")


def interruption(t, sample):
    t.plan([step("backup"), step("restore", source=1)])
    stale = reopen(t)
    t.claim()
    try:
        stale.claim()
    except Conflict:
        pass
    else:
        raise AssertionError("旧窗口可重复领取步骤")
    t = reopen(t)
    require(t.s["state"] == "running", "中断后未保留执行记录")
    t.reconcile(False, "演练中断，确认没有输出")
    require(not t.s["queue"] and t.s["results"][-1]["status"] == "unconfirmed",
            "未核实的步骤触发了后续操作")
    return "旧窗口无法重复领取，中断时等待核对并取消依赖步骤"


def scripted_plan(t, sample):
    actions = iter([dict(action="search", query="查找", group="files", page=0),
                    dict(action="expand", ids=["find"]),
                    dict(action="plan", steps=[step("find", {"keyword":"实验报告"})]),
                    dict(action="finish", answer="找到一个样本", evidence=[1])])

    class Script:
        def chat_text(self, messages):
            state = json.loads(messages[-1]["content"])
            require(sample.name not in messages[-1]["content"] and
                    str(sample.parent) not in json.dumps(state, ensure_ascii=False) and
                    all("receipt" not in r for r in state["results"]), "规划摘要含本地数据")
            return json.dumps(next(actions))

    def planner(state):
        return decide(envelope(state), Script())["decision"]

    t.think(planner, provider="script")
    require(t.s["state"] == "review" and not t.s["results"], "模拟规划跳过核对或未产生计划")
    t.perform(Context(sample.parent, root=sample.parent))
    t.think(planner, provider="script")
    require(t.s["state"] == "done" and t.s["refs"] == [1] and t.s["decisions"] == 4,
            "模拟决策或证据编号有误")
    return "四次脚本决策完成检索、展开、规划和总结，规划摘要未携带样本路径"


SAMPLE = "离线演练\n实验数据 42\n".encode()
CASES = (
    ("roundtrip", "查找、重开、备份与还原", backup_roundtrip),
    ("empty", "空结果处理", empty_search),
    ("changed", "备份变更", changed_output),
    ("denied", "用户拒绝", rejection),
    ("interrupted", "执行中断与并发", interruption),
    ("protocol", "模拟规划协议", scripted_plan),
)


def run(cancel=lambda: False):
    rows = []
    for key, title, check in CASES:
        if cancel():
            break
        start = perf_counter()
        try:
            with TemporaryDirectory(prefix="ict-check-") as folder:
                root = Path(folder).resolve()
                sample = root / "演练专用-实验报告.txt"
                sample.write_bytes(SAMPLE)
                goal = "查找实验报告" if key == "protocol" else "先查找实验报告再备份"
                task = Session.create(Journal(root/"tasks.db"), build(), goal)
                detail = check(task, sample)
                require(sample.read_bytes() == SAMPLE, "原始样本已改变")
            passed = True
        except AssertionError as exc:
            passed, detail = False, str(exc)
        except Exception as exc:
            passed, detail = False, f"执行异常（{type(exc).__name__}）"
        rows.append(dict(key=key, title=title, passed=passed, detail=detail,
                         ms=round((perf_counter()-start)*1000, 1)))
    return dict(mode="offline", total=len(CASES), passed=sum(r["passed"] for r in rows),
                stopped=len(rows) != len(CASES), cases=rows)


def render(report):
    lines = [f"离线演练通过 {report['passed']}/{report['total']}  ·  仅使用临时样本与模拟决策"]
    if report["stopped"]:
        lines.append("已停止，未运行的场景不计为通过。")
    for row in report["cases"]:
        lines.append(f"{'通过' if row['passed'] else '未通过'} · {row['title']} · {row['ms']} ms")
        lines.append("  " + row["detail"])
    return "\n".join(lines)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args()
    result = run()
    print(json.dumps(result, ensure_ascii=False, indent=2) if args.json else render(result))
    raise SystemExit(int(result["passed"] != result["total"]))
