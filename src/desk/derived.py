"""Bounded local derivations, scoped by owner and revision. Never cache writes."""
from collections import OrderedDict
from concurrent.futures import Future
from threading import Lock
from time import monotonic


class Derived:
    def __init__(self,limit=32,capacity=8*1024**2,ttl=600):
        if limit<0 or capacity<0 or ttl<=0:
            raise ValueError('缓存配额无效')
        self.ttl = ttl
        self.peak = self.expired = self.evictions = self.bypassed = 0
        self.lock = Lock()
        self.rows = OrderedDict()
        self.pending = {}
        self.generation = 0
        self.limit = limit
        self.capacity = capacity
        self.used = self.saved = 0

    def stats(self):
        with self.lock:
            return dict(entries=len(self.rows),bytes=self.used,peak=self.peak,saved=self.saved,
                        expired=self.expired,evictions=self.evictions,bypassed=self.bypassed)

    def clear(self):
        with self.lock:
            self.generation += 1
            self.rows.clear()
            self.used = 0

    def get(self,scope,key,compute,valid=lambda:True,*,timeout=30):
        if not scope or not valid():
            raise InterruptedError("来源授权失效")
        with self.lock:
            generation = self.generation
            k = generation,scope,key
            for stale in [item for item,(end,_) in self.rows.items() if end<=monotonic()]:
                self.used -= len(self.rows.pop(stale)[1])
                self.expired += 1
            if k in self.rows:
                self.rows.move_to_end(k)
                self.saved += 1
                return self.rows[k][1]
            leader = k not in self.pending
            future = self.pending.setdefault(k,Future())
        if not leader:
            deadline = monotonic()+timeout
            while not future.done():
                if not valid() or generation!=self.generation:
                    raise InterruptedError("来源已更新")
                remaining = deadline-monotonic()
                if remaining<=0:
                    raise TimeoutError("等待同一资料的解析超时")
                try:
                    future.result(timeout=min(.05,remaining))
                except TimeoutError:
                    continue
            result = future.result()
            if not valid():
                raise InterruptedError("来源已更新")
            with self.lock:
                if generation!=self.generation:
                    raise InterruptedError("来源已更新")
                self.saved += 1
            return result
        try:
            data = compute()
            if type(data)!=bytes:
                raise TypeError("仅缓存不可变字节")
            if not valid():
                raise InterruptedError("来源已更新")
            with self.lock:
                if generation!=self.generation:
                    raise InterruptedError("来源已更新")
                if self.limit and len(data)<=self.capacity:
                    self.rows[k] = monotonic()+self.ttl,data
                    self.used += len(data)
                    while self.used>self.capacity or len(self.rows)>self.limit:
                        self.used -= len(self.rows.popitem(last=False)[1][1])
                        self.evictions += 1
                    self.peak = max(self.peak,self.used)
                else:
                    self.bypassed += 1
                future.set_result(data)
            return data
        except BaseException as exc:
            future.set_exception(exc)
            raise
        finally:
            with self.lock:
                del self.pending[k]
