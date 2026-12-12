"""A local reading can be partial. Never turn missing evidence into removals."""
from collections import Counter
from dataclasses import dataclass, field
import subprocess

ERRORS = (OSError, ValueError, KeyError, TypeError, ImportError, subprocess.SubprocessError)


@dataclass(frozen=True)
class Entry:
    group: str
    key: str
    name: str
    value: str
    guidance: str = ""

    def line(self):
        return f"{self.group} · {self.name}    {self.value}"

    def describe(self):
        return self.line() + "\n\n" + self.guidance


@dataclass
class Report:
    rows: list = field(default_factory=list)
    notes: list = field(default_factory=list)
    complete: set = field(default_factory=set)

    def collect(self, group, read):
        items = []
        try:
            for row in read():
                if row.group != group:
                    raise ValueError("采样范围异常。")
                items.append(row)
            if len({row.key for row in items}) != len(items):
                raise ValueError("采样标识重复。")
        except ERRORS as exc:
            self.rows.extend(items)
            self.notes.append(f"{group} 未完整读取（{type(exc).__name__}），不比较该范围。")
            return
        self.rows.extend(items)
        self.complete.add(group)

    def summary(self):
        counts = Counter(r.group for r in self.rows)
        return "\n".join(["  ·  ".join(f"{g} {n} 项" for g, n in counts.items()) or "没有取得可列出的项目。",
                          *self.notes])

    def state(self):
        groups = {group: {} for group in self.complete}
        for row in self.rows:
            if row.group in groups:
                groups[row.group][row.key] = [row.name, row.value]
        return groups


def changes(before, after):
    lines = []
    for group in sorted(before.keys() | after.keys()):
        if group not in before or group not in after:
            lines.append(group + " · 有一次采集缺失，跳过对比。")
            continue
        old, new = before[group], after[group]
        for key in sorted(old.keys() | new.keys()):
            if key not in old:
                lines.append(f"新增 · {group} · {'  '.join(new[key])}")
            elif key not in new:
                lines.append(f"不再列出 · {group} · {'  '.join(old[key])}")
            elif old[key] != new[key]:
                label = old[key][0] if old[key][0] == new[key][0] else f"{old[key][0]} → {new[key][0]}"
                lines.append(f"变化 · {group} · {label}    {old[key][1]} → {new[key][1]}")
    return lines or (["可比范围内没有变化。"] if before.keys() & after.keys() else ["没有可比较的范围。"])
