"""Persistent memory and provider-neutral turn orchestration."""
from contextlib import closing
from copy import deepcopy
from math import ceil, fsum, isfinite, sqrt
import json
import sqlite3
from uuid import uuid4

from .memory_selection import Memory, WRITE_RULES, answer_with_memory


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
            db.execute("""CREATE TABLE IF NOT EXISTS memories (
                id TEXT PRIMARY KEY, title TEXT NOT NULL, detail TEXT NOT NULL,
                embedding_model TEXT NOT NULL, vector TEXT NOT NULL
            )""")

    def save(self, memory):
        vector = unit_vector(self.embed(memory.detail))
        with closing(sqlite3.connect(self.path)) as db, db:
            db.execute("INSERT INTO memories VALUES (?, ?, ?, ?, ?)",
                       (memory.id, memory.title, memory.detail,
                        self.embedding_model, json.dumps(vector)))

    def rank(self, query):
        with closing(sqlite3.connect(self.path)) as db:
            rows = db.execute(
                "SELECT id, title, detail, vector FROM memories WHERE embedding_model = ?",
                (self.embedding_model,),
            ).fetchall()
        if not rows:
            return []
        query_vector = unit_vector(self.embed(query))
        scored = []
        for memory_id, title, detail, encoded in rows:
            score = fsum(a * b for a, b in zip(query_vector, json.loads(encoded), strict=True))
            scored.append((score, Memory(memory_id, title, detail)))
        return [memory for _, memory in sorted(scored, key=lambda item: (-item[0], item[1].id))]


def run_turn(prefix, store, model):
    """Run a turn. model(stage, prefix, payload) must return a structured mapping.

    Each invocation starts from the supplied messages. Append the payload as
    stage-specific instructions and tool data, never as a previous search response.
    Only the returned answer string is for display.
    """
    saved_prefix = deepcopy(list(prefix))

    def call(stage, messages, payload):
        return model(stage, deepcopy(messages), deepcopy(payload))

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
        ranked = store.rank(query)
        total = len(ranked)
        cutoff = max(1, total // 2) if total else 0
        page_size = max(20, (total + 9) // 10)
        response = answer_with_memory(
            saved_prefix, query, lambda _: iter(ranked[:cutoff]),
            lambda messages, request: call("select", messages, request), finish,
            page_size=page_size, max_pages=max(1, ceil(cutoff / page_size)),
        )

    answer = response["answer"]
    should_store = response["should_store_memory"]
    if not isinstance(answer, str) or not answer.strip() or type(should_store) is not bool:
        raise ValueError("Expected a nonempty answer and a boolean write decision")
    if should_store:
        write_prefix = saved_prefix + [{"role": "assistant", "content": answer}]
        detail = call("summarize", write_prefix, {
            "rules": WRITE_RULES,
            "instruction": "只输出总结后的完整记忆，填写 detail。",
        })["detail"]
        if not isinstance(detail, str) or not detail.strip():
            raise ValueError("Expected a nonempty full memory summary")
        title = call("title", write_prefix, {
            "rules": WRITE_RULES, "detail": detail,
            "instruction": "只根据这份详述生成约 15–20 字的标题，标明对象和区分要素，填写 title。",
        })["title"]
        store.save(Memory(uuid4().hex, title, detail))
    return answer
