"""Bounded backtracking over immutable project and version IDs, independent of UI/LLM."""
from dataclasses import dataclass


class Conflict(ValueError):
    """An incompatible candidate. Only these errors permit automatic backtracking."""


@dataclass
class Budget:
    remaining: int = 600

    def use(self):
        if self.remaining <= 0:
            raise ValueError("求解预算用尽，请减少同时安装的项目")
        self.remaining -= 1


def solve(goals, candidates, validate, *, excluded=(), budget=None):
    """validate(selection) may reject a complete graph based on actual archive metadata."""
    budget = budget or Budget()
    failures = []

    def visit(selected, pending, blocked):
        budget.use()
        if not pending:
            try:
                return selected, validate(selected)
            except Conflict as exc:
                failures.append(str(exc)[:300])
                return None
        project, pin, chain = pending[0]
        path = chain + (project,)
        if len(path) > 32 or len(selected) > 64 or len(pending) > 200:
            raise ValueError("依赖图超过任务上限")
        options = [selected[project]] if project in selected else candidates(project)
        tried = False
        for release in options:
            budget.use()
            if ((pin and release.key != pin) or release.key in excluded
                    or (project, None) in blocked or (project, release.key) in blocked):
                continue
            tried = True
            if project in selected:
                return visit(selected, pending[1:], blocked)
            new = {**selected, project: release}
            forbid = blocked | {(p, v) for kind, p, v in release.edges if kind == "incompatible"}
            if any((p, None) in forbid or (p, v.key) in forbid for p, v in new.items()):
                failures.append(f"{project}@{release.key} 与已选版本互斥")
                continue
            requires = [(p, v, path) for kind, p, v in release.edges if kind == "required"]
            result = visit(new, requires + pending[1:], forbid)
            if result is not None:
                return result
        if not tried:
            failures.append(" → ".join(path) + " 无兼容版本" + (f"（指定 {pin}）" if pin else ""))
        return None

    if not goals or len(goals) > 12:
        raise ValueError("每次指定 1 至 12 个目标")
    result = visit({}, [(p, v, ()) for p, v in goals.items()], set())
    if result is None:
        raise Conflict("；".join(list(dict.fromkeys(failures))[:5]) or "依赖无解")
    return result
