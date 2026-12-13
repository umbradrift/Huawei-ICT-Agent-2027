"""On-device retrieval. Candidates are not planner hints until selected by the user."""
from collections import defaultdict, deque
from contextlib import closing
from math import ceil, fsum, isfinite
import json
import re
import sqlite3
import time

from ..memory_history import entries, normalize
from ..memory_workflow import unit_vector


def tags(row):
    found = set()
    if row["topic"]:
        found.add("主题="+normalize(row["topic"]))
    for kind, name in re.findall(r"(项目|人物|设备|课程|文件|目标|软件)[=:：]\s*([^\s，,。；;、\n]{1,60})",
                                 row["title"]+"\n"+row["detail"]):
        found.add(kind+"="+normalize(name))
    return found


def grams(value):
    value = normalize(value)
    return {value[i:i+2] for i in range(len(value)-1)} or {value}


def path_scores(rows, anchors, depth=2):
    if not 1 <= depth <= 3:
        raise ValueError("关联深度为一至三层。")
    links = defaultdict(list)
    by_id = {}
    for row in rows:
        key = row["id"]
        by_id[key] = tags(row)
        for tag in by_id[key]:
            links[tag].append(key)
    paths = {key:() for key in anchors if key in by_id}
    queue = deque(paths)
    visited = set()
    while queue:
        key = queue.popleft()
        if len(paths[key]) >= depth:
            continue
        for tag in sorted(by_id[key]):
            if tag in visited or len(links[tag]) > 60:
                continue
            visited.add(tag)
            for other in links[tag]:
                if other not in paths:
                    paths[other] = (*paths[key], tag)
                    queue.append(other)
    return paths


def similarity(query, encoded):
    if not encoded:
        return 0.
    try:
        values = json.loads(encoded)
        if not isinstance(values,list) or len(values) != len(query):
            return 0.
        result = fsum(x*y for x,y in zip(query,values))
        return max(0.,min(1.,result)) if isfinite(result) else 0.
    except (TypeError, ValueError, OverflowError):
        return 0.


class Index:
    def __init__(self, path):
        from ..memory_history import offline_embed
        self.embed = offline_embed
        self.rows = entries(path)
        self.vectors = {}
        self.tokens = {}
        if self.rows:
            with closing(sqlite3.connect(path)) as db:
                columns = {r[1] for r in db.execute("PRAGMA table_info(memories)")}
                if "title_vector" in columns:
                    active = {r["id"] for r in self.rows}
                    self.vectors = {k:(d,t) for k,d,t in db.execute(
                        "SELECT id,vector,title_vector FROM memories WHERE embedding_model=?",
                        ("offline-ngrams-v1",)) if k in active}
        for row in self.rows:
            self.tokens[row["id"]] = grams(row["title"]), grams(row["detail"])

    def search(self, query, *, seen=(), anchor=None, depth=2, limit=None, now=None):
        now = time.time() if now is None else now
        query = normalize(query)
        if not query and anchor is None:
            return []
        rows = [r for r in self.rows if r["expires"] is None or r["expires"] > now]
        skip = set(seen)
        direct = {}
        q = grams(query)
        v = unit_vector(self.embed(query)) if query else ()
        if anchor is None:
            for r in rows:
                key = r["id"]
                title, body = self.tokens[key]
                hit = len(q & (title | body))/len(q)
                exact = query in normalize(r["detail"]) or query in normalize(r["title"])
                if not exact and hit < .08 and query not in r["topic"]:
                    continue
                d,t = self.vectors.get(key,(None,None))
                fused = .60*similarity(v,d)+.40*similarity(v,t)
                reliability = (r["wins"]+1)/(r["ratings"]+2)
                days = max(0, now-(r["created"] or now))/86400
                freshness = .78+.22/(1+days/90)
                score = (.5*hit+.25*fused+.2*exact+.05*len(q & title)/len(q))
                score *= (.75+.5*reliability)*freshness
                if score >= .12:
                    direct[key] = score
            anchors = sorted(direct,key=direct.get,reverse=True)[:3]
        else:
            skip.add(anchor)
            anchors = [anchor]
        paths = path_scores(rows,anchors,depth)
        ranked = []
        for r in rows:
            key = r["id"]
            if key in skip:
                continue
            path = paths.get(key,())
            score = max(direct.get(key,0), (.45 if anchor else .13)/len(path) if path else 0)
            if score:
                reason = " → ".join(path) if path else (
                    "标题与正文联合匹配" if key in self.vectors else "本机字词匹配")
                ranked.append({**r,"relevance":round(score,4),"reason":reason,"hops":len(path)})
        top = max(10,min(50,ceil(len(rows)*.1))) if limit is None else max(1,min(50,limit))
        return sorted(ranked,key=lambda r:(-r["relevance"],-(r["created"] or 0),r["id"]))[:top]


def similar(path):
    """Review hints only. No automatic merging, invalidation or fact replacement."""
    groups = defaultdict(list)
    matches = []
    for row in entries(path):
        for tag in sorted(tags(row) | {"标题="+normalize(row["title"])[:6]}):
            for prior in groups[tag][-20:]:
                a,b = grams(prior["detail"]),grams(row["detail"])
                reason = ""
                if len(a & b)/len(a | b) >= .7:
                    reason = "内容接近"
                elif row["kind"] == prior["kind"] and row["kind"] in {"preference","fact"}:
                    reason = "同一对象，核对事实或偏好"
                if reason:
                    matches.append((reason,prior["id"],row["id"]))
            groups[tag].append(row)
    return list(dict.fromkeys(matches))[:50]
