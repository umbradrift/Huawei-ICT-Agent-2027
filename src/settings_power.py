"""Preview-bound power changes, with readback and persistent reversal records."""
from contextlib import closing
from dataclasses import asdict, dataclass
import json
import sqlite3
import time
from uuid import UUID

from .windows_settings import POWER

SUPPLIES = {"ac": "接通电源", "dc": "使用电池"}
LABELS = {"lid": "合上盖子", "sleep": "空闲后睡眠", "screen": "空闲后关闭屏幕"}
LID = ("不采取操作", "睡眠", "休眠", "关机")


def value_text(key, value):
    if key == "lid":
        return LID[value] if 0 <= value < len(LID) else "未知动作"
    if not value:
        return "从不"
    return f"{value} 秒" if value % 60 else f"{value//60} 分钟"


@dataclass(frozen=True)
class Change:
    key: str
    old: int
    new: int


@dataclass(frozen=True)
class Plan:
    scheme: str
    supply: str
    items: tuple[Change, ...]
    undo: int = 0

    def describe(self):
        lines = ["恢复原设置" if self.undo else "调整当前电源方案",
                 f"范围  {SUPPLIES[self.supply]} · 方案 {self.scheme}", ""]
        for item in self.items:
            lines.append(f"{LABELS[item.key]}    {value_text(item.key, item.old)} → {value_text(item.key, item.new)}")
            if item.key == "lid":
                lines.append("合盖前请保存工作。合盖仍运行时保持通风，勿放入背包。")
            if item.key == "sleep" and item.new == 0:
                lines.append("即使开盖也不会因空闲自动睡眠，耗电和发热可能增加。")
            if item.key == "screen":
                lines.append("熄屏与睡眠相互独立，电脑可能先进入睡眠。")
        lines += ["", "修改会持续生效，关闭助手不会还原。请在任务结束后选择恢复。"
                  if not self.undo else "这会写回记录中的旧值。"]
        return "\n".join(lines)


def goals(topic, supply, minutes):
    if supply not in SUPPLIES:
        raise ValueError("请选择供电方式。")
    if topic == "lid":
        if supply != "ac":
            raise ValueError("合盖下载仅限接通电源。")
        return (("lid", 0), ("sleep", 0))
    if topic not in ("sleep", "screen") or type(minutes) is not int or not 0 <= minutes <= 1440:
        raise ValueError("请填写 1 至 1440 的整数分钟，接通电源可用 0 表示从不。")
    if supply == "dc" and minutes == 0:
        raise ValueError("使用电池时请设置有限的时间。")
    return ((topic, minutes*60),)


def valid(key, value):
    return type(value) is int and 0 <= value <= (3 if key == "lid" else 0xffffffff)


class PowerSession:
    def __init__(self, path, backend):
        self.path, self.api = path, backend
        self.pending = None
        with closing(sqlite3.connect(path)) as db, db:
            db.execute("""CREATE TABLE IF NOT EXISTS power_changes (
                id INTEGER PRIMARY KEY, stamp REAL, payload TEXT, status TEXT)""")

    def history(self):
        with closing(sqlite3.connect(self.path)) as db:
            return db.execute("SELECT id,stamp,payload,status FROM power_changes ORDER BY id DESC LIMIT 100").fetchall()

    def _record(self, plan):
        with closing(sqlite3.connect(self.path)) as db, db:
            return db.execute("INSERT INTO power_changes(stamp,payload,status) VALUES (?,?,?)",
                              (time.time(), json.dumps(asdict(plan)), "待复核")).lastrowid

    def _finish(self, row, status):
        with closing(sqlite3.connect(self.path)) as db, db:
            db.execute("UPDATE power_changes SET status=? WHERE id=?", (status, row))

    def preview(self, topic, supply="ac", minutes=None):
        self.pending = None
        desired = goals(topic, supply, minutes)
        scheme = self.api.active()
        if topic == "lid" and not self.api.has_lid():
            raise ValueError("未确认此设备有合盖开关，无法应用。")
        items = []
        for key, target in desired:
            old = self.api.read(scheme, supply, key)
            if not valid(key, old):
                raise ValueError("当前值不受支持，请在 Windows 中核对。")
            items.append(Change(key, old, target))
        if all(i.old == i.new for i in items):
            raise ValueError("当前方案已符合要求，无需写入。")
        self.pending = Plan(scheme, supply, tuple(items))
        return self.pending

    def restore(self, row):
        self.pending = None
        with closing(sqlite3.connect(self.path)) as db:
            record = db.execute("SELECT payload,status FROM power_changes WHERE id=?", (row,)).fetchone()
        if not record or record[1] not in ("已复核", "待复核", "需手动核对"):
            raise ValueError("此记录不可恢复。")
        try:
            data = json.loads(record[0])
            scheme, supply = str(UUID(data["scheme"])), data["supply"]
            items = tuple(Change(**item) for item in data["items"])
            keys = tuple(i.key for i in items)
            if (supply not in SUPPLIES or keys not in (("sleep",), ("screen",), ("lid", "sleep"))
                    or ("lid" in keys and supply != "ac") or data["undo"]
                    or any(i.key not in POWER or not valid(i.key, i.old) or not valid(i.key, i.new) for i in items)):
                raise ValueError()
        except (ValueError, TypeError, KeyError, AttributeError):
            raise ValueError("不是有效的原始修改记录。") from None
        if self.api.active() != scheme:
            raise ValueError("请先切回记录中的电源方案。")
        changes = []
        for item in items:
            if item.old == item.new:
                continue
            now = self.api.read(scheme, supply, item.key)
            if now == item.old:
                continue
            if now != item.new:
                raise ValueError("设置已被另外修改，不覆盖新值。")
            changes.append(Change(item.key, now, item.old))
        if not changes:
            raise ValueError("记录中的旧值已在使用，无需恢复。")
        self.pending = Plan(scheme, supply, tuple(changes), row)
        return self.pending

    def _verify(self, plan, after=False):
        if self.api.active() != plan.scheme:
            raise ValueError("活动电源方案发生变化。")
        for item in plan.items:
            if item.key == "lid" and not self.api.has_lid():
                raise ValueError("未确认设备合盖开关。")
            if self.api.read(plan.scheme, plan.supply, item.key) != (item.new if after else item.old):
                raise ValueError("电源设置与预期不符，请重新读取。")

    def _rollback(self, plan, attempted):
        try:
            for item in reversed(attempted):
                current = self.api.read(plan.scheme, plan.supply, item.key)
                if current == item.new:
                    self.api.write(plan.scheme, plan.supply, item.key, item.old)
            if self.api.active() == plan.scheme:
                self.api.activate(plan.scheme)
            self._verify(plan)
            return "已回退"
        except (OSError, ValueError):
            return "需手动核对"

    def apply(self, plan, *, confirmed=False):
        if confirmed is not True or plan is None or plan is not self.pending:
            raise ValueError("需要用户确认当前预览。")
        self.pending = None
        self._verify(plan)
        row = self._record(plan)
        attempted = []
        try:
            for item in plan.items:
                if item.new == item.old:
                    continue
                if (self.api.active() != plan.scheme or
                        self.api.read(plan.scheme, plan.supply, item.key) != item.old):
                    raise ValueError("写入前检测到设置变化。")
                attempted.append(item)
                self.api.write(plan.scheme, plan.supply, item.key, item.new)
            self._verify(plan, after=True)
            self.api.activate(plan.scheme)
            self._verify(plan, after=True)
        except (OSError, ValueError) as exc:
            status = self._rollback(plan, attempted) if attempted else "未执行"
            self._finish(row, status)
            raise ValueError(f"调整中断，{status}。{exc}") from exc
        with closing(sqlite3.connect(self.path)) as db, db:
            db.execute("UPDATE power_changes SET status='已复核' WHERE id=?", (row,))
            if plan.undo:
                db.execute("UPDATE power_changes SET status='已恢复' WHERE id=?", (plan.undo,))
        return row
