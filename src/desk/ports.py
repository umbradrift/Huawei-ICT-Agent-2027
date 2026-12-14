"""Stable typed dependencies for local multi-input jobs."""
from dataclasses import dataclass
from hashlib import sha256
import json


@dataclass(frozen=True)
class Node:
    key: str
    kind: str
    ports: tuple = ()  # (upstream ID, expected kind), in semantic order
    version: str = ""
    target: str = ""


def compile_plan(nodes,required=()):
    index,targets,versions,visiting = {},set(),{},set()
    for n in nodes:
        if not n.key or n.key in index or n.target and n.target.casefold() in targets:
            raise ValueError("节点重复或输出冲突")
        index[n.key] = n
        if n.target:
            targets.add(n.target.casefold())
    if set(required)-set(index):
        raise ValueError("缺少交付项")

    def visit(key):
        if key in versions:
            return versions[key]
        if key in visiting:
            raise ValueError("步骤存在循环依赖")
        visiting.add(key)
        n = index[key]
        parts = [key,n.kind,n.version,n.target]
        for source,kind in n.ports:
            if source not in index or index[source].kind!=kind:
                raise ValueError("输入不存在或格式不兼容")
            parts.append(visit(source))
        visiting.remove(key)
        versions[key] = sha256(json.dumps(parts).encode()).hexdigest()
        return versions[key]

    for key in sorted(index):
        visit(key)
    return versions


def diff(old,new):
    return {k:("移除" if k not in new else "保留" if old.get(k)==new[k] else "待核对")
            for k in sorted(set(old)|set(new))}
