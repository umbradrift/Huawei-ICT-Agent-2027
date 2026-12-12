"""Plan and combine read-only desktop checks. Only the host supplies local capabilities."""
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
import re
import sqlite3
import subprocess

from . import diagnostics
from .disk_space import CATEGORIES, disk_request, scan, size
from .software_advisor import software_request

TOOLS = {
    "health": "系统诊断（崩溃、负载、系统卷、设备、网络状态、可选温度）",
    "software": "软件助手已记录的近七天登记变化",
    "performance": "绑定游戏当前进程最近调优会话的帧时间记录",
    "space": "所选目录占用与所在卷余量（只统计文件信息）",
}
PLAN = """按用户的排查目标选择必要的只读检查，返回 {"tools":["工具编号"]}。
仅使用目录里的编号，不传参数，不决定目录或程序。不支持的操作不要选择，无适用检查时返回空列表。
游戏卡顿优先结合性能记录和系统负载。检查都是独立的，用户将复核选择。"""
SUMMARY = """根据目标和编号证据给出排查优先级。仅返回 {"summary":"简短综合判断","evidence":[1,2]}。
引用一至三条实际可用的编号，说明哪些现象可能有关、还缺什么。区分历史和实时数据。
不把相关性当作原因，不输出操作命令、链接或完成声明。建议由程序从证据中提供。"""


def _software_goal(goal):
    return software_request(goal) or bool(re.search(
        r"最近.{0,8}(装|更新|升级|变更)|软件变化|安装记录", goal))


def suggest(goal):
    game = re.search(r"游戏|玩.{0,10}卡|掉帧|低帧|帧率|fps|卡帧", goal, re.I)
    slow = re.search(r"卡顿|卡死|变卡|很卡|掉帧|低帧|帧率低|变慢|游戏.{0,8}卡|卡[，。 ]", goal)
    tools = []
    if diagnostics.route(goal) or slow:
        tools.append("health")
    if (slow and "最近" in goal) or _software_goal(goal):
        tools.append("software")
    if game and (slow or re.search(r"性能|帧率|fps", goal, re.I)):
        tools.append("performance")
    if disk_request(re.sub(r"([a-zA-Z])\s+盘", r"\1盘", goal)):
        tools.append("space")
    return tuple(tools)


def requested(text):
    text = text.strip()
    if text.startswith("/"):
        return bool(re.match(r"^/pc(?:\s|$)", text, re.I))
    if re.search(r"模组|(?<![a-z])mods?(?![a-z])|操作当前窗口|接管这个窗口|桌面操作助手", text, re.I):
        return False
    steps = suggest(text)
    # Leave single-purpose conversations and ordinary game questions on their existing routes.
    explicit = (bool({"health", "performance"}.intersection(steps)), "space" in steps, _software_goal(text))
    return sum(explicit) >= 2


def validate(steps):
    if (not isinstance(steps, (list, tuple)) or len(steps) > len(TOOLS)
            or any(type(k) is not str or k not in TOOLS for k in steps)
            or len(set(steps)) != len(steps)):
        raise ValueError("方案含有未知或重复的检查。")
    return tuple(steps)


def plan(goal, ask):
    answer = ask({"goal": goal, "catalog": dict(TOOLS)})
    if not isinstance(answer, dict) or set(answer) != {"tools"}:
        raise ValueError("没有收到有效的检查方案。")
    return validate(answer["tools"])


@dataclass(frozen=True)
class Evidence:
    tool: str
    label: str
    status: str
    fact: str
    step: str
    local: str = ""

    @property
    def available(self):
        return self.status not in {"检查失败", "未采集", "缺少记录"}


@dataclass(frozen=True)
class Result:
    goal: str
    rows: tuple
    stopped: bool

    def render(self):
        lines = [self.goal, "已停止，仅列出已完成部分。" if self.stopped else "本机只读排查 · 未更改系统或文件"]
        priorities = [i for i, row in enumerate(self.rows, 1) if row.status == "需核对"]
        if priorities:
            lines.append("优先核对第 " + "、".join(map(str, priorities)) + " 项。单次采样不能确认原因。")
        elif not any(row.available for row in self.rows):
            lines.append("缺少可用证据，请先补充记录或重试。")
        else:
            lines.append("当前记录不足以确定原因。建议在症状出现时补采。")
        for i, row in enumerate(self.rows, 1):
            lines.extend(["", f"{i}. {row.label} · {row.status}", row.fact])
            if row.local:
                lines.append(row.local)
            lines.append("下一步  " + row.step)
        return "\n".join(lines)

    def payload(self):
        return {"goal": self.goal, "stopped": self.stopped, "evidence": [
            {"id": i, "label": row.label, "status": row.status, "fact": row.fact}
            for i, row in enumerate(self.rows, 1) if row.available]}

    def summarize(self, ask):
        payload = self.payload()
        allowed = {row["id"] for row in payload["evidence"]}
        if not allowed:
            raise ValueError("请先补充可用证据。")
        reply = ask(payload)
        if not isinstance(reply, dict) or set(reply) != {"summary", "evidence"}:
            raise ValueError("分析结果格式有误。")
        ids, summary = reply["evidence"], reply["summary"]
        if (not isinstance(ids, list) or not 1 <= len(ids) <= 3
                or any(type(i) is not int or i not in allowed for i in ids)
                or len(set(ids)) != len(ids) or not isinstance(summary, str)
                or not 1 <= len(summary.strip()) <= 800):
            raise ValueError("分析未引用有效证据，请查看本机报告。")
        return "\n".join(["AI 综合判断（待核实）", summary.strip(), "", *(
            f"第 {i} 项 · {self.rows[i-1].label}  {self.rows[i-1].step}" for i in ids)])


def _finding(tool, item):
    return Evidence(tool, diagnostics.LABELS[item.key], item.status, item.fact, item.step, item.local)


def _history(path):
    if not path.is_file():
        return Evidence("software", "软件变化", "缺少记录", "尚无软件助手历史库。", "先到软件助手建立清单基线。")
    return _finding("software", diagnostics.software(diagnostics.Report(diagnostics.Scope("general")), path))


def _performance(log, binding):
    missing = Evidence("performance", "游戏帧时间", "缺少记录", "未取得当前绑定进程的有效性能记录。",
                       "在游戏前台按 Ctrl+Alt+F11 绑定，进入性能调优采集基线。")
    if not binding or log is None:
        return missing
    session = log.latest(*binding)
    if not session:
        return missing
    for event in reversed(log.events(session)):
        if event["event"] not in ("baseline", "retest", "sample_unavailable", "sample_error"):
            continue
        if event["event"] in ("sample_unavailable", "sample_error"):
            return missing
        report = event["last_report"]
        at = datetime.fromisoformat(event["utc"]).astimezone()
        status = "需核对" if report["status"] == "investigate" else "已采样"
        return Evidence("performance", "游戏帧时间", status,
                        f"历史采样 {at:%Y-%m-%d %H:%M}，目标 {report['target_fps']} FPS，"
                        f"P99 帧间隔 {report['p99_ms']:.2f} ms，每分钟长帧 {report['long_frames_per_min']:.1f} 次。",
                        "在同一场景复测，对比长帧和 P99。", f"游戏  {binding[0]} · 场景  {event['scene']}")
    return missing


def _space(root, data, cancel):
    report = scan(root, cancel=cancel, exclude=data)
    categories = "、".join(f"{CATEGORIES[k]} {size(v)}" for k, v in report.categories.most_common(3))
    folders = [f"{p}  {size(v)}" for p, v in report.folders.most_common(5)]
    status = "部分统计" if report.skipped or report.truncated else "已统计"
    return Evidence("space", "目录占用", status,
                    f"所选目录统计到 {report.files} 个非空文件，逻辑大小 {size(report.logical)}，"
                    f"所在卷剩余 {size(report.free)}。{categories}。"
                    f"跳过或受限 {sum(report.skipped.values())} 项。目录大小不代表可清理空间。",
                    "进入磁盘助手核对大文件和用途。", "\n".join([str(report.root), *folders]))


def run(goal, steps, *, data, reader, log=None, binding=None, root=None,
        cancel=lambda: False, progress=lambda key: None):
    steps = validate(steps)
    if not steps or not goal.strip() or len(goal) > 4000:
        raise ValueError("请填写任务并选择检查项。")
    if "space" in steps and not root:
        raise ValueError("请为目录统计选择本次范围。")
    rows = []
    for key in steps:
        if cancel():
            return Result(goal, tuple(rows), True)
        progress(key)
        try:
            if key == "health":
                report = diagnostics.collect(diagnostics.Scope("general"), reader, cancel=cancel)
                rows.extend(_finding(key, f) for f in report.findings)
            elif key == "software":
                rows.append(_history(Path(data) / "software.sqlite3"))
            elif key == "performance":
                rows.append(_performance(log, binding))
            elif key == "space":
                rows.append(_space(root, Path(data), cancel))
        except InterruptedError:
            return Result(goal, tuple(rows), True)
        except (OSError, ValueError, KeyError, TypeError, ImportError, sqlite3.Error, subprocess.SubprocessError):
            rows.append(Evidence(key, TOOLS[key], "检查失败", "此项未获得可用数据。", "请在对应助手中核对权限和记录。"))
    return Result(goal, tuple(rows), cancel())
