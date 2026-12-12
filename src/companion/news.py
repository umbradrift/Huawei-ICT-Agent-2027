"""Age checks and incremental writes for the existing, reviewed game manuals."""
from datetime import datetime, timezone
from hashlib import sha256
import json
import os

from ..game_online import GameOnline
from ..game_research_service import brave_search
from ..search_audit import SearchAuditAgent


def online(chat, endpoint):
    key = os.environ.get("ICT_BRAVE_SEARCH_KEY")
    if not key:
        raise ValueError("未配置 ICT_BRAVE_SEARCH_KEY。")
    return GameOnline(chat.source_catalog,chat.manuals,SearchAuditAgent(endpoint.chat_text),
                      search=lambda q: brave_search(q,key))


def newest(db, game, topic):
    scope = game+"/"+topic
    rows = db.rows("news",scope)
    return db.get("news",scope,rows[0][0]) if rows else {}


def due(db, game, now=None):
    now = now or datetime.now(timezone.utc)
    result = []
    for topic, days in (("patches",7),("events",1),("esports",2)):
        last = newest(db,game,topic).get("checked_at")
        age = (now-datetime.fromisoformat(last)).days if last else None
        status = "待复查" if age is None or age>=days or age<0 else "近期已查"
        result.append((topic,status,last or "本模块暂无成功检查",days))
    return result


def delta(db, game, topic, result):
    if result.get("status")!="completed" or topic not in ("patches","events","esports"):
        raise ValueError("缺少有效查询结果。")
    before = newest(db,game,topic).get("sources",{})
    sources = before.copy()
    added = []
    counts = 0
    for record in result["records"]:
        if record.get("method")!="search" or not record["excerpt"].strip():
            continue
        counts += 1
        url = record["url"]
        fingerprint = sha256(json.dumps([record["title"],record["excerpt"]],ensure_ascii=False).encode()).hexdigest()
        if sources.get(url)!=fingerprint:
            added.append(record)
            sources[url] = fingerprint
    if not counts:
        raise ValueError("未获得经审核的公开文字，保持原有检查日期。")
    return added,dict(checked_at=result["checked_at"],sources=sources)


def commit(db, manuals, game, topic, result, *, confirmed=False):
    if confirmed is not True:
        raise ValueError("需核对公开资料。")
    added, state = delta(db,game,topic,result)
    if added:
        manuals.save_public_update(game,topic,datetime.fromisoformat(state["checked_at"]),added)
    db.add("news",game+"/"+topic,topic,state,confirmed=True,replace=True)
    return len(added)
