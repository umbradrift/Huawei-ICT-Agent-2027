"""Persistent memory and provider-neutral turn orchestration."""
from contextlib import closing
from copy import deepcopy
from dataclasses import dataclass
from math import ceil, fsum, isfinite, sqrt
import json
from pathlib import Path
import sqlite3
from uuid import uuid4

from .memory_history import attach_default, live, setup
from .memory_selection import Memory, WRITE_RULES, answer_with_memory


@dataclass(frozen=True)
class ScreenshotEvidence:
    game_id: str
    capture_id: str


def unit_vector(values):
    vector = [float(value) for value in values]
    norm = sqrt(fsum(value * value for value in vector))
    if not isfinite(norm) or norm == 0:
        raise ValueError("Expected a finite nonzero embedding")
    return [value / norm for value in vector]


class MemoryStore:
    def __init__(self, path, embed, *, embedding_model: str):
        if not embedding_model.strip():
            raise ValueError("An embedding model identifier is required")
        self.path = path
        self.embed = embed
        self.embedding_model = embedding_model
        with closing(sqlite3.connect(path)) as db, db:
            db.execute("BEGIN IMMEDIATE")
            db.execute("""CREATE TABLE IF NOT EXISTS memories (
                id TEXT PRIMARY KEY, title TEXT NOT NULL, detail TEXT NOT NULL,
                embedding_model TEXT NOT NULL, vector TEXT NOT NULL, title_vector TEXT
            )""")
            if "title_vector" not in {column[1] for column in db.execute("PRAGMA table_info(memories)")}:
                db.execute("ALTER TABLE memories ADD COLUMN title_vector TEXT")
            setup(db)

    def save(self, memory, *, screenshot=None, attach=None):
        """An optional local attachment is committed atomically with both vectors."""
        vector = unit_vector(self.embed(memory.detail))
        title_vector = unit_vector(self.embed(memory.title))
        if len(title_vector) != len(vector):
            raise ValueError("Title and detail embeddings must have the same dimensions")
        with closing(sqlite3.connect(self.path)) as db, db:
            db.execute("""INSERT INTO memories (id, title, detail, embedding_model, vector, title_vector)
                          VALUES (?, ?, ?, ?, ?, ?)""",
                       (memory.id, memory.title, memory.detail,
                        self.embedding_model, json.dumps(vector), json.dumps(title_vector)))
            if attach is not None:
                attach(db, memory.id)
            attach_default(db, memory)
            if screenshot is not None:
                db.execute("""CREATE TABLE IF NOT EXISTS memory_screenshots (
                    memory_id TEXT PRIMARY KEY REFERENCES memories(id) ON DELETE CASCADE,
                    game_id TEXT NOT NULL, capture_id TEXT NOT NULL
                )""")
                db.execute("INSERT INTO memory_screenshots VALUES (?, ?, ?)",
                           (memory.id, screenshot.game_id, screenshot.capture_id))

    def screenshot_evidence(self, memory_id):
        return read_screenshot_evidence(self.path, memory_id)

    def live_versions(self):
        with closing(sqlite3.connect(self.path)) as db:
            return db.execute(f"SELECT id,title,detail FROM memories WHERE embedding_model=? AND {live(db)} ORDER BY id",
                              (self.embedding_model,)).fetchall()

    def _rows(self):
        with closing(sqlite3.connect(self.path)) as db:
            return db.execute(
                f"SELECT id, title, detail, vector FROM memories WHERE embedding_model = ? AND {live(db)}",
                (self.embedding_model,),
            ).fetchall()

    @staticmethod
    def _rank_rows(rows, query_vector, title_vector=None):
        scored = []
        for memory_id, title, detail, encoded in rows:
            vector = json.loads(encoded)
            score = fsum(a * b for a, b in zip(query_vector, vector, strict=True))
            if title_vector is not None:
                title_score = fsum(a * b for a, b in zip(title_vector, vector, strict=True))
                score = 0.6 * score + 0.4 * title_score
            scored.append((score, Memory(memory_id, title, detail)))
        return [memory for _, memory in sorted(scored, key=lambda item: (-item[0], item[1].id))]

    def rank(self, query):
        rows = self._rows()
        return self._rank_rows(rows, unit_vector(self.embed(query))) if rows else []

    def related(self, memory_id, mode="hybrid"):
        if mode not in ("detail", "hybrid"):
            raise ValueError("Unknown related-memory mode")
        rows = self._rows()
        anchor = next((row for row in rows if row[0] == memory_id), None)
        if anchor is None:
            raise KeyError(memory_id)
        detail_vector = json.loads(anchor[3])
        title_vector = self._anchor_title_vector(anchor, len(detail_vector)) if mode == "hybrid" else None
        return self._rank_rows(
            (row for row in rows if row[0] != memory_id), detail_vector, title_vector,
        )

    def _anchor_title_vector(self, anchor, dimensions):
        memory_id, title, _, _ = anchor
        with closing(sqlite3.connect(self.path)) as db:
            encoded, = db.execute(
                "SELECT title_vector FROM memories WHERE id = ? AND embedding_model = ?",
                (memory_id, self.embedding_model),
            ).fetchone()
        if encoded is not None:
            return json.loads(encoded)

        # Legacy rows are backfilled only if chosen as a hybrid lookup anchor.
        vector = unit_vector(self.embed(title))
        if len(vector) != dimensions:
            raise ValueError("Title and detail embeddings must have the same dimensions")
        with closing(sqlite3.connect(self.path)) as db, db:
            db.execute(
                """UPDATE memories SET title_vector = ?
                   WHERE id = ? AND embedding_model = ? AND title_vector IS NULL""",
                (json.dumps(vector), memory_id, self.embedding_model),
            )
        return vector


def read_screenshot_evidence(path, memory_id):
    path = Path(path)
    if not path.is_file():
        return None
    with closing(sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True)) as db:
        if not db.execute("""SELECT 1 FROM sqlite_master
                             WHERE type = 'table' AND name = 'memory_screenshots'""").fetchone():
            return None
        saved = db.execute("SELECT game_id, capture_id FROM memory_screenshots WHERE memory_id = ?",
                           (memory_id,)).fetchone()
        return ScreenshotEvidence(*saved) if saved else None


def run_turn(prefix, store, model, *, on_memory=None):
    """Run a turn. model(stage, prefix, payload) must return a structured mapping.

    Each invocation starts from the supplied messages. Append the payload as
    stage-specific instructions and tool data, never as a previous search response.
    Only the returned answer string is for display.
    """
    saved_prefix = deepcopy(list(prefix))

    versions = None
    def check_versions():
        if versions is not None and versions!=store.live_versions():
            raise ValueError("本轮记忆已变化，已停止使用旧内容，请重新查询。")

    def call(stage, messages, payload):
        check_versions()
        reply = model(stage, deepcopy(messages), deepcopy(payload))
        check_versions()
        return reply

    def finish(messages, result):
        return call("answer", messages, {
            **result,
            "output": {"answer": "string", "should_store_memory": "boolean"},
            "write_decision": "仅当本轮有新的长期有价值事实、偏好或决定时才标记写入。",
        })

    plan = call("query", saved_prefix, {
        "output": {"query": "string or null"},
        "instruction": "需要记忆时概括查询，保留对象、编号、版本和时间等线索。无需检索时返回 null。",
    })
    query = plan["query"]
    if query is None:
        response = finish(saved_prefix, {"status": "skipped"})
    else:
        if not isinstance(query, str) or not query.strip():
            raise ValueError("Query must be a nonempty string or null")
        if isinstance(store,MemoryStore):
            versions = store.live_versions()
        ranked = store.rank(query)
        check_versions()
        total = len(ranked)
        cutoff = max(1, total // 2) if total else 0
        page_size = max(20, (total + 9) // 10)
        response = answer_with_memory(
            saved_prefix, query, lambda _: iter(ranked[:cutoff]),
            lambda messages, request: call("select", messages, request), finish,
            page_size=page_size, max_pages=max(1, ceil(cutoff / page_size)),
            related=getattr(store, "related", None), short_ids=True,
        )

    answer = response["answer"]
    should_store = response["should_store_memory"]
    if not isinstance(answer, str) or not answer.strip() or type(should_store) is not bool:
        raise ValueError("Expected a nonempty answer and a boolean write decision")
    if should_store:
        # Keep shared writing instructions ahead of the adapter's stage discriminator.
        write_prefix = saved_prefix + [
            {"role": "assistant", "content": answer},
            {"role": "user", "content": WRITE_RULES},
        ]
        detail = call("summarize", write_prefix, {
            "instruction": "只输出总结后的完整记忆，填写 detail。",
        })["detail"]
        if not isinstance(detail, str) or not detail.strip():
            raise ValueError("Expected a nonempty full memory summary")
        title = call("title", write_prefix, {
            "detail": detail,
            "instruction": "只根据详述生成带字段的精简标题，填写 title。优先保留事情、对象、日期、版本、状态、编号等。已有足够信息时提取约 5–10 个短要素，缺失项略过。",
        })["title"]
        memory = Memory(uuid4().hex, title, detail)
        if on_memory is None:
            store.save(memory)
        else:
            on_memory(memory)
    return answer
