"""On-device retrieval. Candidates are not planner hints until selected by the user."""
from collections import defaultdict, deque
from array import array
from functools import lru_cache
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


def scope_terms(query):
    """Only explicit leading filters restrict recall. Plain language still uses ranking."""
    required = set()
    text = query.strip()
    while match := re.match(r"(项目|设备|课程|人物|文件|软件|主题)=([^\s，,。；;、]+)(?:[\s，,。；;、]+|$)",text):
        required.add(match[1]+"="+normalize(match[2]))
        text = text[match.end():]
    return required,text


def grams(value):
    value = normalize(value)
    return {value[i:i+2] for i in range(len(value)-1)} or {value}


def explicit_tags(query,rows,labels=None):
    """Prefer a named project/device over a shorter name embedded in it."""
    known = set()
    for row in rows:
        known.update(labels[row["id"]] if labels is not None else tags(row))
    spans = defaultdict(list)
    for tag in known:
        kind,_,name = tag.partition("=")
        if kind=="主题" or len(name)<2 or name not in query:
            continue
        start = query.find(name)
        while start!=-1:
            end = start+len(name)
            if not (name[-1].isdigit() and query[end:end+1].isdigit()):
                spans[kind].append((start,-end,tag))
            start = query.find(name,end)
    matches = set()
    for group in spans.values():
        last_end = 0
        for _,negative_end,tag in sorted(group):
            if -negative_end>last_end:
                last_end = -negative_end
                matches.add(tag)
    return matches


def path_scores(rows, anchors, depth=2, labels=None):
    if not 1 <= depth <= 3:
        raise ValueError("关联深度为一至三层。")
    links = defaultdict(list)
    by_id = {}
    for row in rows:
        key = row["id"]
        by_id[key] = labels[key] if labels is not None else tags(row)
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


def decode_vector(encoded):
    if not encoded:
        return None
    try:
        values = json.loads(encoded)
        if (type(values)!=list or len(values)!=512 or
                any(type(v) not in (int,float) or not isfinite(v) for v in values)):
            return None
        return array("d",values)
    except (TypeError, ValueError, OverflowError, RecursionError):
        return None


def dot(query,values):
    if values is None:
        return 0.
    result = fsum(v*values[i] for i,v in query)
    return max(0.,min(1.,result)) if isfinite(result) else 0.


class Index:
    def __init__(self, path):
        from ..memory_history import offline_embed
        self.embed = offline_embed
        self.path = path
        # Per-index cache. At most 8 MiB of decoded double arrays plus bookkeeping.
        self.decode = lru_cache(maxsize=2048)(decode_vector)
        self.last_query = None
        self.refresh()

    def refresh(self):
        path = self.path
        current = entries(path)
        if getattr(self,"rows",None)==current:
            return
        previous = {r["id"]:r for r in getattr(self,"rows",())}
        tokens = getattr(self,"tokens",{})
        labels = getattr(self,"labels",{})
        self.decode.cache_clear()
        self.rows = current
        self.last_query = None
        self.vectors = {}
        self.tokens = {}
        self.labels = {}
        if self.rows:
            with closing(sqlite3.connect(path)) as db:
                columns = {r[1] for r in db.execute("PRAGMA table_info(memories)")}
                if "title_vector" in columns:
                    active = {r["id"] for r in self.rows}
                    self.vectors = {k:(d,t) for k,d,t in db.execute(
                        "SELECT id,vector,title_vector FROM memories WHERE embedding_model=?",
                        ("offline-ngrams-v1",)) if k in active}
        for row in self.rows:
            k = row["id"]
            if previous.get(k)==row:
                self.labels[k],self.tokens[k] = labels[k],tokens[k]
            else:
                self.labels[k] = tags(row)
                self.tokens[k] = grams(row["title"]), grams(row["detail"])

    def search(self, query, *, seen=(), anchor=None, depth=2, limit=None, now=None):
        self.refresh()
        now = time.time() if now is None else now
        required,query = scope_terms(query)
        query = normalize(query)
        if not query and not required and anchor is None:
            return []
        rows = [r for r in self.rows if required<=self.labels[r["id"]] and (r["expires"] is None or r["expires"] > now)]
        if not rows:
            return []
        skip = set(seen)
        direct,matched = {},{}
        q = grams(query)
        if anchor and not any(r["id"]==anchor for r in rows):
            return []
        if query and anchor is None:
            if self.last_query!=(query,self.embed):
                dense = unit_vector(self.embed(query))
                self.vector = [(i,v) for i,v in enumerate(dense) if v] if len(dense)==512 else []
                self.last_query = query,self.embed
            v = self.vector
        else:
            v = ()
        if anchor is None and not query:
            direct = {r["id"]:1. for r in rows}
            matched = {k:"、".join(sorted(required)) for k in direct}
            anchors = []
        elif anchor is None:
            explicit = explicit_tags(query,rows,self.labels)
            named = set()
            for tag in explicit:
                kind,_,name = tag.partition("=")
                if (kind+"="+name in query or kind+":"+name in query or kind+"："+name in query
                        or name+kind in query or kind+name in query):
                    named.add(tag)
            for r in rows:
                key = r["id"]
                title, body = self.tokens[key]
                hit = len(q & (title | body))/len(q)
                exact = query in normalize(r["detail"]) or query in normalize(r["title"])
                entities = explicit & self.labels[key] if explicit else set()
                if not entities and not exact and hit < .08 and query not in r["topic"]:
                    continue
                d,t = self.vectors.get(key,(None,None))
                fused = .60*dot(v,self.decode(d))+.40*dot(v,self.decode(t))
                reliability = (r["wins"]+1)/(r["ratings"]+2)
                days = max(0, now-(r["created"] or now))/86400
                freshness = .78+.22/(1+days/90)
                score = (.5*hit+.25*fused+.2*exact+.05*len(q & title)/len(q))
                if entities:
                    score += (.22*len(entities)+.2*len(entities & named))/len(explicit)
                    matched[key] = "、".join(sorted(entities))
                score *= (.75+.5*reliability)*freshness
                if score >= .12:
                    direct[key] = score
            anchors = sorted(direct,key=direct.get,reverse=True)[:3]
        else:
            skip.add(anchor)
            anchors = [anchor]
        paths = path_scores(rows,anchors,depth,self.labels)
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
                if key in matched:
                    reason = "明确提及 "+matched[key]
                ranked.append({**r,"relevance":round(score,4),"reason":reason,"hops":len(path)})
        top = max(10,min(50,ceil(len(rows)*.1))) if limit is None else max(1,min(50,limit))
        if entries(self.path)!=self.rows:
            self.refresh()
            raise ValueError("检索期间记忆有变，请重新检索。")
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
