"""Bounded process-local usage ledger. Never retain messages, URLs or credentials."""
from collections import OrderedDict, Counter
from contextlib import contextmanager
from contextvars import ContextVar
from hashlib import sha256
from threading import Lock
from time import perf_counter
from uuid import uuid4
import json

FIELDS = "groups goal notes hints denied error group page query cards more manuals results".split()
observer = ContextVar("planner_observer",default=None)
scope = ContextVar("usage_scope",default=None)


def encode(state,layout):
    if layout=="A":
        return json.dumps(state,ensure_ascii=False,allow_nan=False)
    if layout!="G" or set(state)!=set(FIELDS):
        raise ValueError("规划字段或布局不兼容")
    return json.dumps({k:state[k] for k in FIELDS},ensure_ascii=False,allow_nan=False,separators=(",",":"))


def normalize(raw):
    unknown = dict(input=None,hit=None,output=None,quality="unknown")
    if not isinstance(raw,dict):
        return unknown
    details = raw.get("prompt_tokens_details") or {}
    if not isinstance(details,dict):
        return dict(unknown,quality="invalid")
    n,h,m,c,o = (raw.get("prompt_tokens"),raw.get("prompt_cache_hit_tokens"),
                 raw.get("prompt_cache_miss_tokens"),details.get("cached_tokens"),raw.get("completion_tokens"))
    if any(x is not None and (type(x)!=int or not 0<=x<2**53) for x in (n,h,m,c,o)):
        return dict(unknown,quality="invalid")
    if h is not None and c is not None and h!=c:
        return dict(unknown,quality="invalid")
    h = h if h is not None else c
    if n is None and h is not None and m is not None:
        n = h+m
        if n>=2**53:
            return dict(unknown,quality="invalid")
    if n is not None and ((h is not None and h>n) or (m is not None and m>n)
                          or (None not in (h,m) and h+m!=n)):
        return dict(unknown,quality="invalid")
    return dict(input=n,hit=h,output=o,quality="known" if None not in (n,h) else "unknown")


class Ledger:
    def __init__(self,limit=2048):
        self.lock = Lock()
        self.rows = OrderedDict()
        self.limit = limit
        self.enabled = True
        self.generation = 0

    def reset(self,enabled=True):
        with self.lock:
            self.enabled = enabled
            self.generation += 1
            self.rows.clear()

    def add(self,key,row,generation):
        with self.lock:
            if self.enabled and generation==self.generation and key not in self.rows:
                self.rows[key] = dict(row)
                if len(self.rows)>self.limit:
                    self.rows.popitem(last=False)

    def summary(self,task=None):
        with self.lock:
            rows = [r for r in self.rows.values() if task is None or r["task"]==task]
        groups = {}
        for row in rows:
            label = "/".join([row["route"],row["role"],row["layout"],row["model"]])
            g = groups.setdefault(label,Counter())
            g["calls"] += 1
            g["failed"] += int(not row["ok"])
            g["milliseconds"] += row["ms"]
            g[row["quality"]] += 1
            for k in ("input","output","hit"):
                if row[k] is not None and (k!="hit" or row["quality"]=="known"):
                    g[k] += row[k]
            if row["quality"]=="known":
                g["comparable"] += row["input"]
        return {key:dict(g) for key,g in groups.items()}

    def report(self,task=None):
        lines = ["仅本进程最近 2048 次 · 数量按已报告值累加，缺失不作零命中。模型显示摘要。"]
        for name,g in self.summary(task).items():
            denom = g.get("comparable",0)
            rate = f"{g['hit']/denom:.1%}" if denom else "未知"
            lines.append(f"{name} · {g['calls']} 次，失败 {g['failed']} · {g['milliseconds']} ms\n"
                         f"输入 {g.get('input','未知')}，输出 {g.get('output','未知')}，缓存 {g.get('hit','未知')}"
                         f" / {denom} 可比较 · {rate} · 有效 {g.get('known',0)}，异常 {g.get('invalid',0)}")
        return "\n".join(lines) if len(lines)>1 else "暂无计量记录"


ledger = Ledger()


@contextmanager
def stage(task,role,layout="A",route="direct",capture=None):
    token = scope.set((task,role,layout,route,capture))
    try:
        yield
    finally:
        scope.reset(token)


@contextmanager
def attempt(model,role):
    task,role,layout,route,capture = scope.get() or (None,role,"A","direct",None)
    generation = ledger.generation
    start = perf_counter()
    key = uuid4().hex
    value = {}
    ok = False
    try:
        yield value
        ok = True
    finally:
        usage = normalize(value.get("usage"))
        if capture is not None:
            capture.update(usage)
        row = dict(task=task,role=role,layout=layout,route=route,
                   model=sha256(model.encode()).hexdigest()[:10],
                   ms=round((perf_counter()-start)*1000),ok=ok,**usage)
        if capture is None:
            ledger.add(key,row,generation)
            if observer.get() is not None:
                observer.get().update(usage)
