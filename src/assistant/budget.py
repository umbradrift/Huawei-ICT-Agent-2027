"""Conservative planning estimates. Provider-side spending limits remain independent."""
from contextlib import contextmanager
from . import meter

# Costs in micro-yuan. A per-million-token price in yuan is numerically
# the same rate in micro-yuan per token. Unknown usage keeps its full reserve.
FIELDS = (
    ("input_limit","累计输入 token 预算"),
    ("output_limit","累计输出 token 预算"),
    ("cost_limit","累计费用预算（微元，100 万微元为 1 元）"),
    ("input_reserve","每次预留输入 token"),
    ("output_reserve","每次预留输出 token"),
    ("input_rate","输入单价（元 / 百万 token，向上取整）"),
    ("output_rate","输出单价（元 / 百万 token，向上取整）"),
)


def validate(values):
    if any(type(values.get(k,0))!=int or not 0<=values.get(k,0)<=10**12 for k,_ in FIELDS):
        raise ValueError("预算请填写非负整数")
    for key in ("input","output"):
        if (values.get(key+"_limit") or values.get("cost_limit")) and not values.get(key+"_reserve"):
            raise ValueError("启用预算后请设置对应的单次预留量")
        if values.get("cost_limit") and not values.get(key+"_rate"):
            raise ValueError("金额预算需提供两种单价，未知报价不能视为免费。")


def totals(state,extra=0):
    rows = state.get("planner_trace",[])
    calls = state.get("decisions",0)
    result = {}
    missing = max(0,calls-len(rows))
    for key in ("input","output"):
        amounts = [row.get(key) for row in rows]
        unknown = missing+amounts.count(None)
        result[key] = sum(v for v in amounts if v is not None)+(unknown+extra)*state.get(key+"_reserve",0)
        result[key+"_unknown"] = unknown
    if state.get("input_rate") and state.get("output_rate"):
        result["cost"] = sum(result[k]*state[k+"_rate"] for k in ("input","output"))
    else:
        result["cost"] = None
    return result


def check(state,extra):
    validate(state)
    estimated = totals(state,extra)
    for key,label in (("input","输入"),("output","输出"),("cost","费用")):
        cap = state.get(key+"_limit")
        if cap and estimated[key]>cap:
            raise ValueError(f"剩余{label}预算不足以预留 {extra} 次请求。请调整预算或改用本机规划。")


def report(state):
    if not any(state.get(k+"_limit") for k in ("input","output","cost")):
        return ""
    values = totals(state)
    price = "未知" if values["cost"] is None else f"{values['cost']/1000000:.6f} 元"
    return (f"规划预算估算 · 输入 {values['input']}，输出 {values['output']}，按当前单价 {price}。"
            f"未报告输入 / 输出 {values['input_unknown']} / {values['output_unknown']} 次，按预留计。"
            "单次实际用量可能超过预留，不含额外平台费用。")


@contextmanager
def observe(trace):
    sample = {}
    generation = meter.ledger.generation
    token = meter.observer.set(sample)
    try:
        yield
    finally:
        meter.observer.reset(token)
        if meter.ledger.enabled and generation==meter.ledger.generation:
            trace.update(sample)
