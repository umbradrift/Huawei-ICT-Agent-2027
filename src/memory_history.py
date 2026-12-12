"""Versioned personal knowledge and opt-in learning. Historical records never grant capabilities."""
from contextlib import closing
from datetime import datetime
import json
import re
import sqlite3
import time
from uuid import uuid4

from .memory_selection import Memory

KINDS = {"fact": "事实", "preference": "偏好", "event": "事件", "procedure": "操作经验", "failure": "失败经验"}


def setup(db):
    db.execute("""CREATE TABLE IF NOT EXISTS memory_meta (
        id TEXT PRIMARY KEY, kind TEXT NOT NULL, topic TEXT NOT NULL, state TEXT NOT NULL,
        created REAL, replaced_by TEXT, recipe TEXT DEFAULT '[]', baseline INTEGER DEFAULT 0,
        expires INTEGER)""")
    if "expires" not in {r[1] for r in db.execute("PRAGMA table_info(memory_meta)")}:
        db.execute("ALTER TABLE memory_meta ADD COLUMN expires INTEGER")
    db.execute("""CREATE INDEX IF NOT EXISTS knowledge_topic ON memory_meta(topic,state)""")
    db.execute("""CREATE TABLE IF NOT EXISTS memory_feedback(
        memory_id TEXT, run TEXT, at REAL, success INTEGER, saved INTEGER, saved_steps INTEGER DEFAULT 0,
        PRIMARY KEY(memory_id,run))""")
    if "saved_steps" not in {r[1] for r in db.execute("PRAGMA table_info(memory_feedback)")}:
        db.execute("ALTER TABLE memory_feedback ADD COLUMN saved_steps INTEGER DEFAULT 0")
    if not db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='memories'").fetchone():
        return
    db.execute("""INSERT OR IGNORE INTO memory_meta(id,kind,topic,state)
        SELECT id,'event','','active' FROM memories""")
    if db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='desktop_experiences'").fetchone():
        db.execute("""UPDATE memory_meta SET kind='procedure' WHERE kind='event' AND id IN
            (SELECT memory_id FROM desktop_experiences)""")


def live(db, key="id"):
    if not db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='memory_meta'").fetchone():
        return "1"
    expired = (" OR expires <= CAST(strftime('%s','now') AS INTEGER)" if any(r[1] == "expires" for r in
                                                    db.execute("PRAGMA table_info(memory_meta)")) else "")
    return f"{key} NOT IN (SELECT id FROM memory_meta WHERE state!='active'{expired})"


def classify(memory):
    if "桌面操作 ·" in memory.title:
        return "procedure"
    if re.search("偏好|更喜欢|习惯", memory.title):
        return "preference"
    if re.search("失败经验|未成功|无效方案", memory.title):
        return "failure"
    return "event"


def normalize(value):
    return "".join(value.casefold().split())


def attach_default(db, memory):
    db.execute("INSERT OR IGNORE INTO memory_meta(id,kind,topic,state,created) VALUES(?,?,?,'active',?)",
               (memory.id, classify(memory), "", time.time()))


def entries(path, include_old=False):
    if not path.is_file():
        return []
    with closing(sqlite3.connect(path)) as db, db:
        tables = {r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        if "memories" not in tables:
            return []
        if ("memory_meta" not in tables or "expires" not in {r[1] for r in db.execute("PRAGMA table_info(memory_meta)")}
                or "saved_steps" not in {r[1] for r in db.execute("PRAGMA table_info(memory_feedback)")}):
            setup(db)
        db.row_factory = sqlite3.Row
        return [dict(row) for row in db.execute("""SELECT m.id,m.title,m.detail,x.kind,x.topic,x.expires,
            CASE WHEN x.state='active' AND x.expires<=CAST(strftime('%s','now') AS INTEGER) THEN 'expired' ELSE x.state END AS state,
            x.created,x.replaced_by,x.recipe,x.baseline,COUNT(f.at) AS uses,COUNT(f.success) AS ratings,
            COALESCE(SUM(f.saved_steps),0) AS saved_steps,
            COALESCE(SUM(f.success),0) AS wins,MAX(CASE WHEN f.success=1 THEN f.at END) AS last_win,
            COALESCE(SUM(f.saved),0) AS saved FROM memories m JOIN memory_meta x ON x.id=m.id
            LEFT JOIN memory_feedback f ON f.memory_id=m.id WHERE (x.state='active' AND (x.expires IS NULL OR x.expires>CAST(strftime('%s','now') AS INTEGER))) OR ?
            GROUP BY m.id ORDER BY m.rowid DESC""", (include_old,))]


def conflicts(path, kind, topic, title, detail):
    return [r for r in entries(path) if (normalize(r["detail"]) == normalize(detail)
            or normalize(r["title"]) == normalize(title)
            or (topic and r["topic"] == normalize(topic) and kind in ("fact", "preference") and r["kind"] == kind))]


def store_version(store, kind, topic, title, detail, previous=(), recipe=(), baseline=0, expires=None):
    if expires is not None and (type(expires) is not int or expires <= time.time()):
        raise ValueError("请填写未来的失效时间。")
    if (kind not in KINDS or len(topic) > 120 or not 1 <= len(title.strip()) <= 180
            or not 1 <= len(detail.strip()) <= 4000 or len(set(previous)) != len(previous)):
        raise ValueError("请核对记忆类型、标题、主题和详述。")
    if recipe and (kind not in ("procedure", "preference") or len(recipe) > 40):
        raise ValueError("只有已核对的经验和偏好可保留步骤建议。")
    memory = Memory(uuid4().hex, title.strip(), detail.strip())
    topic = normalize(topic)

    def version(db, key):
        db.execute("UPDATE memory_meta SET state='expired' WHERE state='active' AND expires<=CAST(strftime('%s','now') AS INTEGER)")
        for old in previous:
            if db.execute("""UPDATE memory_meta SET state='superseded',replaced_by=?
                    WHERE id=? AND state='active'""", (key, old)).rowcount != 1:
                raise ValueError("旧记忆已变化，请刷新后重试。")
        for t, d, k, tag in db.execute("""SELECT m.title,m.detail,x.kind,x.topic FROM memories m
                JOIN memory_meta x ON m.id=x.id WHERE x.state='active' AND m.id != ?""", (key,)):
            if normalize(d) == normalize(detail):
                raise ValueError("已有相同内容，请先选择已有记录合并。")
            if (normalize(t) == normalize(title) or
                    (topic and k == kind and kind in ("preference", "fact") and tag == topic)):
                raise ValueError("同名或同主题记录已存在，请先核对冲突。")
        db.execute("""INSERT INTO memory_meta(id,kind,topic,state,created,recipe,baseline,expires)
                   VALUES(?,?,?,'active',?,?,?,?)""",
                   (key, kind, topic, time.time(), json.dumps(list(recipe)), baseline, expires))
    store.save(memory, attach=version)
    return memory.id


def invalidate(path, ids):
    with closing(sqlite3.connect(path)) as db, db:
        setup(db)
        for key in ids:
            if db.execute("UPDATE memory_meta SET state='inactive' WHERE id=? AND state='active'",
                          (key,)).rowcount != 1:
                raise ValueError("有记录已失效，请刷新。")


def purge(db, key):
    tables = {row[0] for row in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    for table in ("memory_feedback", "memory_screenshots", "desktop_experiences"):
        if table in tables:
            db.execute(f"DELETE FROM {table} WHERE memory_id=?", (key,))
    if "memory_meta" in tables:
        db.execute("DELETE FROM memory_meta WHERE id=?", (key,))
    db.execute("DELETE FROM memories WHERE id=?", (key,))


def mark_used(path, keys, run):
    if not keys:
        return
    with closing(sqlite3.connect(path)) as db, db:
        for key in keys:
            db.execute(f"""INSERT OR IGNORE INTO memory_feedback(memory_id,run,at,success,saved)
                SELECT id,?,?,NULL,0 FROM memory_meta WHERE id=? AND {live(db)}""", (run, time.time(), key))


def feedback(path, key, run, success, decisions=None, steps=None):
    with closing(sqlite3.connect(path)) as db, db:
        setup(db)
        row = db.execute("SELECT baseline,recipe FROM memory_meta WHERE id=? AND state='active' "
                         "AND (expires IS NULL OR expires>CAST(strftime('%s','now') AS INTEGER))", (key,)).fetchone()
        if row is None or type(success) is not bool:
            raise ValueError("无法评价该记忆。")
        saved = max(0, row[0]-decisions) if success and decisions is not None else 0
        saved_steps = max(0, len(json.loads(row[1]))-steps) if success and steps is not None else 0
        changed = db.execute("""INSERT INTO memory_feedback(memory_id,run,at,success,saved,saved_steps)
            VALUES(?,?,?,?,?,?) ON CONFLICT(memory_id,run) DO UPDATE SET at=excluded.at,success=excluded.success,
            saved=excluded.saved,saved_steps=excluded.saved_steps WHERE memory_feedback.success IS NULL""",
            (key, run, time.time(), int(success), saved, saved_steps))
        return bool(changed.rowcount)


def reliability(db, key):
    if not db.execute("SELECT 1 FROM sqlite_master WHERE name='memory_feedback'").fetchone():
        return .5
    n, wins = db.execute("SELECT COUNT(success),COALESCE(SUM(success),0) FROM memory_feedback WHERE memory_id=?",
                         (key,)).fetchone()
    return (wins+1)/(n+2)


def score(goal, row):
    q = normalize(goal)
    if not q:
        return 0
    words = {q[i:i+2] for i in range(len(q)-1)} or {q}
    target = normalize(row["title"] + " " + row["detail"])
    matches = sum(w in target for w in words)
    rate = (row["wins"]+1)/(row["ratings"]+2)
    return (matches/len(words) + int(q in target)) * (.7 + .6*rate)


def suggest(path, goal):
    ranked = sorted(((score(goal, row), row) for row in entries(path)), key=lambda r: -r[0])
    return [row for value, row in ranked if value > .08][:6]


def statistics(row):
    when = datetime.fromtimestamp(row["last_win"]).strftime("%Y-%m-%d") if row["last_win"] else "暂无"
    return (f"引用或评价 {row['uses']} 次，成功 {row['wins']}，失败 {row['ratings']-row['wins']}，"
            f"未评价 {row['uses']-row['ratings']}，最近成功 {when}。"
            f"按成功评价估算，较原任务累计少用 {row['saved']} 次规划请求、{row['saved_steps']} 步。")


def frequent(journal):
    """Mine only repeated, successful, non-text parameters. Return suggestions, never a permission."""
    counts = {}
    with closing(sqlite3.connect(journal.path)) as db:
        for body, in db.execute("SELECT body FROM assistant_tasks ORDER BY modified DESC LIMIT 100"):
            state = json.loads(body)
            if state["state"] != "done":
                continue
            seen = set()
            for row in state["results"]:
                if row["status"] == "ok" and row["tool"] in {"images", "documents", "clipboard", "media",
                                                               "processes", "archives", "graphics", "ocr"}:
                    key = (row["tool"], json.dumps(row["step"]["args"], sort_keys=True))
                    seen.add(key)
            for key in seen:
                counts[key] = counts.get(key, 0)+1
    return [(k, json.loads(args), n) for (k, args), n in counts.items() if n >= 2]


def local_store(path):
    """Offline fallback. Never compare its lexical vectors to a remote embedding space."""
    from .memory_workflow import MemoryStore
    from hashlib import blake2b

    def embed(text):
        seq = normalize(text)
        vector = [0]*512
        for n in (1, 2):
            for i in range(len(seq)-n+1):
                token = seq[i:i+n].encode()
                index = int.from_bytes(blake2b(token, digest_size=2).digest(), "big") % 512
                vector[index] += n
        return vector

    return MemoryStore(path, embed, embedding_model="offline-ngrams-v1")


def task_lesson(state, catalog):
    steps, notes, positions = [], [], {}
    for row in state["results"]:
        key = row["tool"]
        if key not in catalog.tools:
            continue
        tool = catalog.tools[key]
        notes.append(f"{tool.title}（{row['status']}）")
        if row["status"] in {"ok", "confirmed", "failed", "missing", "unconfirmed"}:
            notes.append(row["fact"][:160])
        if row["status"] in {"ok", "confirmed"}:
            params = row["step"]["args"]
            # No paths, raw search strings, authorization or previous input handles.
            if all(not isinstance(v, str) for v in tool.args.values()):
                positions[row["id"]] = len(steps)+1
                steps.append({"tool": key, "args": params, "source": positions.get(row["step"]["source"], 0)})
    if not notes:
        raise ValueError("还没有可总结的执行结果。")
    good = state["state"] == "done" and all(r["status"] in {"ok", "confirmed"} for r in state["results"])
    if any(row.get("metrics", {}).get("verdict") == "observed_regression" for row in state["results"]):
        good = False
    return ("procedure" if good else "failure", "任务目标  " + state["goal"][:350] +
            "\n已观察的步骤  " + " → ".join(notes), steps if good else [])


def linked(path, ids):
    if not ids:
        return []
    if len(ids) > 3 or len(set(ids)) != len(ids):
        raise ValueError("最多引用三条不同的记忆。")
    current = {row["id"]: row for row in entries(path)}
    if not all(key in current for key in ids):
        raise ValueError("所选记忆已变化或失效，请清除后重新选择。")
    return [dict(kind=KINDS[current[k]["kind"]], title=current[k]["title"],
                 detail=current[k]["detail"][:800]) for k in ids]


def specialist_preferences(directory):
    """Summarize only existing local history. Never inspect live files or infer consent."""
    from collections import Counter
    from pathlib import PureWindowsPath, PurePosixPath

    suggestions = []
    software = directory / "software.sqlite3"
    if software.is_file() and not software.is_symlink():
        with closing(sqlite3.connect(software.resolve().as_uri()+"?mode=ro", uri=True)) as db:
            latest = db.execute("SELECT data FROM snapshots ORDER BY id DESC LIMIT 1").fetchone()
        drives = Counter()
        for app in json.loads(latest[0]) if latest else ():
            path = PureWindowsPath(app.get("location") or "")
            if path.is_absolute() and re.fullmatch(r"[a-zA-Z]:", path.drive):
                drives[path.drive.upper()] += 1
        for drive, count in drives.most_common(3):
            if count >= 2:
                suggestions.append(("安装位置", f"软件安装位置偏好 · {drive}",
                                    f"最近清单有 {count} 个软件登记在 {drive} 盘。若允许选择，优先考虑该盘。"))
    drafts = directory / "drafts"
    counts = Counter()
    if not drafts.is_dir() or drafts.is_symlink():
        return suggestions
    paths = [p for p in drafts.glob("*.sqlite3") if re.fullmatch("[a-f0-9]{32}", p.stem) and not p.is_symlink()]
    for path in sorted(paths, key=lambda p: p.stat().st_mtime, reverse=True)[:50]:
        try:
            with closing(sqlite3.connect(path.resolve().as_uri()+"?mode=ro", uri=True)) as db:
                row = db.execute("SELECT steps,cursor FROM draft WHERE status='applied'").fetchone()
                if not row:
                    continue
                done, = db.execute("SELECT done FROM receipt").fetchone()
            pairs = [pair for group in json.loads(row[0])[:row[1]] for pair in group]
            if len(pairs) != done:
                continue
            seen = set()
            for a, b in pairs:
                old, new = PurePosixPath(a), PurePosixPath(b)
                if (new.parent != old.parent and new.parent.name and new.parent.name.isprintable()
                        and len(new.parent.name) <= 50 and re.fullmatch(r"\.[a-z0-9]{1,8}", old.suffix.lower())):
                    seen.add((old.suffix.lower(),new.parent.name))
            counts.update(seen)
        except (OSError, sqlite3.Error, ValueError, TypeError):
            continue
    for (suffix, name), n in counts.most_common(10):
        if n >= 2:
            suggestions.append(("归类"+suffix, f"{suffix} 分类偏好",
                                f"{n} 次已应用的整理都把 {suffix} 文件移入名为「{name}」的目录。建议优先按此归类。"))
    return suggestions
