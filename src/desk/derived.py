"""Bounded local derivations, scoped by owner and revision. Never cache writes."""
from collections import OrderedDict
from concurrent.futures import Future
from threading import Lock


class Derived:
    def __init__(self,limit=32,capacity=8*1024**2):
        self.lock = Lock()
        self.rows = OrderedDict()
        self.pending = {}
        self.generation = 0
        self.limit = limit
        self.capacity = capacity
        self.used = self.saved = 0

    def clear(self):
        with self.lock:
            self.generation += 1
            self.rows.clear()
            self.used = 0

    def get(self,scope,key,compute,valid=lambda:True):
        if not scope or not valid():
            raise InterruptedError("来源授权失效")
        with self.lock:
            generation = self.generation
            k = generation,scope,key
            if k in self.rows:
                self.rows.move_to_end(k)
                self.saved += 1
                return self.rows[k]
            leader = k not in self.pending
            future = self.pending.setdefault(k,Future())
        if not leader:
            result = future.result()
            if not valid() or generation!=self.generation:
                raise InterruptedError("来源已更新")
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
                if len(data)<=self.capacity:
                    self.rows[k] = data
                    self.used += len(data)
                    while self.used>self.capacity or len(self.rows)>self.limit:
                        self.used -= len(self.rows.popitem(last=False)[1])
                future.set_result(data)
            return data
        except BaseException as exc:
            future.set_exception(exc)
            raise
        finally:
            with self.lock:
                del self.pending[k]
