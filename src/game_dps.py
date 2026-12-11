"""Reproducible observed/confirmed-hit rotation estimates for Genshin and Wuthering Waves."""
from collections import defaultdict
from math import fsum, isfinite

SUPPORTED_GAMES = ("genshin-impact", "wuthering-waves")


def _number(value, label, *, minimum=0, maximum=1e12):
    if type(value) not in (int, float) or not minimum <= value <= maximum or not isfinite(value):
        raise ValueError(f"{label}缺失或超出范围。")
    return value


def _build_damage(build):
    required = {"stat", "scaling", "flat", "bonus", "defense", "resistance", "other"}
    if not isinstance(build, dict) or build.keys() != required:
        raise ValueError("构筑估算缺少经过确认的伤害乘区。")
    stat = _number(build["stat"], "面板属性")
    scaling = _number(build["scaling"], "技能倍率", maximum=100)
    flat = _number(build["flat"], "额外基础伤害")
    bonus = _number(build["bonus"], "总加成", minimum=-1, maximum=50)
    defense = _number(build["defense"], "防御乘数", maximum=1)
    resistance = _number(build["resistance"], "抗性乘数", maximum=10)
    other = _number(build["other"], "其他已确认的合并乘数", maximum=100)
    return (stat * scaling + flat) * (1 + bonus) * defense * resistance * other


def rotation_dps(game_id, seconds, hits):
    if game_id not in SUPPORTED_GAMES:
        raise ValueError("首版支持原神、鸣潮。")
    seconds = _number(seconds, "循环秒数", minimum=0.01, maximum=3600)
    if not isinstance(hits, list) or not 1 <= len(hits) <= 300:
        raise ValueError("请确认至少一条伤害记录。")
    damage_by_role = defaultdict(list)
    totals = []
    for hit in hits:
        required = {"role", "move", "hits", "targets"}
        optional = {"crit_rate", "crit_bonus"}
        if (not isinstance(hit, dict) or not required <= hit.keys()
                or hit.keys() - required - optional - {"damage", "build"}
                or len(hit.keys() & {"damage", "build"}) != 1):
            raise ValueError("每条需要角色、技能、每段伤害、段数和每段同伤害目标数。")
        for field in ("role", "move"):
            if not isinstance(hit[field], str) or not hit[field].strip() or len(hit[field]) > 120:
                raise ValueError("请确认每条记录的角色和技能。")
        for field, maximum in [("hits", 10000), ("targets", 100)]:
            if type(hit[field]) is not int or not 1 <= hit[field] <= maximum:
                raise ValueError("命中段数和目标数必须是范围内的正整数。")
        damage = (_build_damage(hit["build"]) if "build" in hit
                  else _number(hit["damage"], "已确认的单段伤害"))
        if optional & hit.keys():
            if not optional <= hit.keys():
                raise ValueError("暴击率和额外暴击伤害必须同时提供。")
            damage *= (1 + _number(hit["crit_rate"], "暴击率", maximum=1)
                       * _number(hit["crit_bonus"], "额外暴击伤害", maximum=20))
        total = damage * hit["hits"] * hit["targets"]
        role = hit["role"].strip()
        damage_by_role[role].append(total)
        totals.append({"role": role, "move": hit["move"], "damage": total})

    total = fsum(item["damage"] for item in totals)
    return {
        "game": game_id, "seconds": seconds, "total_damage": total, "dps": total / seconds,
        "roles": [{"role": role, "damage": fsum(values),
                   "dps": fsum(values) / seconds, "share": fsum(values) / total if total else 0}
                  for role, values in damage_by_role.items()],
        "moves": totals,
    }


def parse_hit_lines(text):
    rows = []
    for line in text.splitlines():
        if not line.strip():
            continue
        cells = [value.strip() for value in line.split("|")]
        if len(cells) not in (5, 7):
            raise ValueError("每条一行，使用 5 列或附带暴击数据的 7 列。")
        role, move, damage, hits, targets, *crit = cells
        row = {"role": role, "move": move, "damage": float(damage), "hits": int(hits), "targets": int(targets)}
        if crit:
            row.update(crit_rate=float(crit[0].removesuffix("%")) / 100,
                       crit_bonus=float(crit[1].removesuffix("%")) / 100)
        rows.append(row)
    return rows


def parse_build_lines(text):
    rows = []
    for line in text.splitlines():
        if not line.strip():
            continue
        cells = [value.strip() for value in line.split("|")]
        if len(cells) not in (11, 13):
            raise ValueError("每条构筑估算需要 11 列，附暴击数据时为 13 列。")
        role, move, stat, scaling, flat, bonus, defense, resistance, other, hits, targets, *crit = cells
        build = {
            "stat": float(stat), "scaling": float(scaling.removesuffix("%")) / 100,
            "flat": float(flat), "bonus": float(bonus.removesuffix("%")) / 100,
            "defense": float(defense), "resistance": float(resistance), "other": float(other),
        }
        row = {"role": role, "move": move, "build": build, "hits": int(hits), "targets": int(targets)}
        if crit:
            row.update(crit_rate=float(crit[0].removesuffix("%")) / 100,
                       crit_bonus=float(crit[1].removesuffix("%")) / 100)
        rows.append(row)
    return rows
