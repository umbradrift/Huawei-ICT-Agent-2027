"""Local checkup. Only counts and diagnostic metrics are retained for comparison."""

import json
import sqlite3
import subprocess
from contextlib import closing

from .. import diagnostics, windows_settings
from ..assistant.catalog import Output
from ..software_inventory import inventory


def checkup(ctx):
    report = diagnostics.collect(
        diagnostics.Scope("general"), ctx.reader, ctx.data / "software.sqlite3", cancel=ctx.cancel
    )
    ctx.check()
    metrics = {k: v for k, v in report.metrics.items() if type(v) in (int, float)}
    if "events" in report.metrics:
        metrics["crashes"] = len(report.metrics["events"])
    detail = [report.render()]
    missing = [diagnostics.LABELS[r.key] for r in report.findings if r.status in ("检查失败", "未采集")]
    for label, reader in [
        ("硬件", lambda: ctx.reader("hardware")),
        ("软件", inventory),
        ("启动项", windows_settings.startup),
    ]:
        ctx.check()
        try:
            value = reader()
            if label == "硬件":
                (r,) = value
                detail.append(
                    f"CPU  {r['cpu']}\n显卡  {'、'.join(r['gpu'])}\n内存  {r['ram'] / 2**30:.1f} GiB"
                )
                metrics["ram_gib"] = round(r["ram"] / 2**30, 1)
            elif label == "软件":
                apps, skipped = value
                detail.append(f"软件登记 {len(apps)} 项，跳过 {skipped} 处。")
                if not skipped:
                    metrics["apps"] = len(apps)
                else:
                    missing.append("软件部分范围")
            else:
                rows, skipped = value
                detail.append(
                    f"启动登记 {len(rows)} 项（不等同于启用），跳过 {len(skipped)} 处。\n"
                    + "\n".join(name for name, _ in rows[:20])
                )
                if not skipped:
                    metrics["startup"] = len(rows)
                else:
                    missing.append("启动项部分范围")
        except (OSError, ValueError, KeyError, TypeError, ImportError, subprocess.SubprocessError):
            missing.append(label)
    ctx.check()
    if not metrics:
        return Output("没有取得可用体检样本。", "\n".join(detail), status="missing")
    with closing(sqlite3.connect(ctx.data / "checkup.sqlite3")) as db, db:
        db.execute("CREATE TABLE IF NOT EXISTS samples (at TEXT DEFAULT CURRENT_TIMESTAMP, data TEXT)")
        previous = db.execute("SELECT at,data FROM samples ORDER BY rowid DESC LIMIT 1").fetchone()
        db.execute("INSERT INTO samples(data) VALUES(?)", (json.dumps(metrics),))
        db.execute(
            "DELETE FROM samples WHERE rowid NOT IN (SELECT rowid FROM samples ORDER BY rowid DESC LIMIT 20)"
        )
    if previous:
        prior = json.loads(previous[1])
        changes = []
        for key, title in (
            ("crashes", "近 24 小时崩溃记录"),
            ("apps", "软件登记"),
            ("startup", "启动登记"),
            ("devices", "设备异常码"),
            ("free", "可用空间 GiB"),
            ("cpu", "CPU %"),
            ("memory", "内存占用 %"),
        ):
            if key in metrics and key in prior:
                changes.append(f"{title}  {prior[key]} → {metrics[key]}")
        detail.append(f"对比 {previous[0]} UTC\n" + ("\n".join(changes) or "缺少可比项。"))
    attention = [r for r in report.findings if r.status == "需核对"]
    fact = f"建议核对 {len(attention)} 项。" + (
        "、".join(diagnostics.LABELS[r.key] for r in attention) or "仅反映本次样本。"
    )
    if missing:
        fact += " 未完整采集  " + "、".join(missing)
    metrics.update(partial=bool(missing), attention=len(attention))
    return Output(fact, "\n\n".join(detail), metrics)
