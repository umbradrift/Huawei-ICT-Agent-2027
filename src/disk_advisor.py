"""Read-only disk advice. Host maps numbered suggestions to the current report."""
from .action_review import Gate
from .disk_space import CATEGORIES, DAY

PROMPT = """你是 Windows 磁盘空间顾问。只返回 {"answer":"中文解释","suggest":[候选整数编号]}。
按本轮问题解释占用大头、最近变化和优先处理顺序。整盘剩余与目录逻辑大小口径不同。
没有历史时不可推断哪天增长，扫描不完整要说明。区分缓存、个人文件、存档、游戏资源。
只能从 candidates 中推荐少量值得人工复核的文件，不确定时返回空列表。不能假设软件已卸载，
不能输出命令、要求永久删除或声称已执行。暂存可以恢复，只有另行确认清除后才可能释放空间。
用户拒绝后遵从其建议调整，不再提议被拒项。"""


def advise(report, question, decide, review):
    choices = report.candidates[:60]
    summary = dict(question=question, volume_total_bytes=report.total, volume_free_bytes=report.free,
                   scope_bytes=report.logical, limited=bool(report.skipped or report.truncated),
                   categories={CATEGORIES[k]: n for k, n in report.categories.items()},
                   trend={k: v for k, v in report.trend.items() if k != "increases"},
                   growth_bytes=[n for _, n in report.trend.get("increases", [])[:6]],
                   largest=[(CATEGORIES[i.kind], i.length) for i in report.largest[:10]])
    gate, excluded, events = Gate(review), set(), []
    for _ in range(3):
        candidates = [{"id": n, "type": CATEGORIES[item.kind], "age_days": int(
                       (report.at-item.identity[3]/1e9)/DAY), "bytes": item.length,
                       "storage_estimate": item.storage}
                      for n, item in enumerate(choices) if n not in excluded]
        reply = decide(dict(summary, candidates=candidates, events=list(events)))
        ids = reply.get("suggest")
        answer = reply.get("answer")
        if (not isinstance(answer, str) or not 0 < len(answer.strip()) <= 3000 or not isinstance(ids, list)
                or len(ids) > 60 or any(type(i) is not int or not 0 <= i < len(choices) or i in excluded
                                       for i in ids) or len(set(ids)) != len(ids)):
            events.append("建议格式无效或包含不可用编号，只能从当前列表选择。")
            continue
        selected = [choices[i] for i in ids]
        warnings = []
        if any(i.keeper for i in selected):
            warnings.append("建议中包含重复下载包，移走副本可能影响依赖原路径的程序。")
        if len(ids) >= 50:
            warnings.append("一次建议处理至少 50 项，请核对范围。")
        denied = gate.check("磁盘暂存建议", [i.relative for i in selected], warnings, len(ids))
        if not denied:
            return answer, ids
        excluded.update(ids)
        events.append(denied["message"])
    return "未得到符合要求的方案，本轮没有执行任何文件操作。", []
