"""Local smoke test for embedding, persisting, searching and expanding memories."""

import argparse
from contextlib import closing, contextmanager
from dataclasses import asdict, dataclass
import json
from pathlib import Path
import socket
import sqlite3
import struct
import subprocess
import tempfile
import time
from urllib.error import URLError
from urllib.request import ProxyHandler, Request, build_opener

import numpy as np


POOL_DIMENSIONS = 1024
VECTOR_DIMENSIONS = 1792
PATH = Path(__file__).parent
LOCAL_HTTP = build_opener(ProxyHandler({}))


class Embedder:
    def __init__(self, port, projection):
        self.base_url = f"http://127.0.0.1:{port}"
        with projection.open("rb") as file:
            header_size = struct.unpack("<Q", file.read(8))[0]
            tensors = json.loads(file.read(header_size))
            data = file.read()
        self.weight = self._tensor(data, tensors["linear.weight"])
        self.bias = self._tensor(data, tensors["linear.bias"])
        if self.weight.shape != (VECTOR_DIMENSIONS, POOL_DIMENSIONS):
            raise ValueError(f"Unexpected projection shape: {self.weight.shape}")

    @staticmethod
    def _tensor(data, metadata):
        if metadata["dtype"] != "F32":
            raise ValueError(f"Unexpected projection type: {metadata['dtype']}")
        start, end = metadata["data_offsets"]
        return np.frombuffer(data[start:end], dtype="<f4").reshape(metadata["shape"])

    def encode(self, text):
        body = json.dumps({"input": text}, ensure_ascii=False).encode()
        request = Request(
            f"{self.base_url}/v1/embeddings",
            data=body,
            headers={"Content-Type": "application/json"},
        )
        with LOCAL_HTTP.open(request, timeout=30) as response:
            pooled = np.array(json.load(response)["data"][0]["embedding"], dtype="<f4")
        if pooled.shape != (POOL_DIMENSIONS,) or np.isclose(np.linalg.norm(pooled), 1):
            raise ValueError("Expected an unnormalized 1024-d vector from llama.cpp")
        vector = self.weight @ pooled + self.bias
        norm = np.linalg.norm(vector)
        if not np.isfinite(norm) or norm <= 0:
            raise ValueError("Invalid projected embedding")
        return np.asarray(vector / norm, dtype="<f4")


@contextmanager
def model_server(binary, model, threads, log_path):
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]

    with log_path.open("w", encoding="utf-8") as log:
        process = subprocess.Popen(
            [
                str(binary), "--model", str(model), "--embedding", "--pooling", "mean",
                "--embd-normalize", "-1", "-ngl", "0", "-c", "512", "-np", "1",
                "-t", str(threads), "-tb", str(threads), "--threads-http", "1",
                "--poll", "0", "--poll-batch", "0", "--host", "127.0.0.1", "--port", str(port),
            ],
            stdout=log,
            stderr=subprocess.STDOUT,
        )
        try:
            deadline = time.monotonic() + 25
            while process.poll() is None and time.monotonic() < deadline:
                try:
                    with LOCAL_HTTP.open(f"http://127.0.0.1:{port}/health", timeout=1):
                        break
                except (URLError, TimeoutError):
                    time.sleep(0.1)
            else:
                raise RuntimeError(f"llama.cpp did not become ready:\n{log_path.read_text()[-2500:]}")
            yield port
        finally:
            if process.poll() is None:
                process.terminate()
                try:
                    process.wait(timeout=3)
                except subprocess.TimeoutExpired:
                    process.kill()
                    process.wait()


@dataclass
class Hit:
    id: str
    summary: str
    score: float


def build_index(path, memories, embedder):
    with closing(sqlite3.connect(path)) as db, db:
        db.execute("""
            CREATE TABLE memories(
                id TEXT PRIMARY KEY,
                scope TEXT NOT NULL,
                summary TEXT NOT NULL,
                detail TEXT NOT NULL,
                summary_vector BLOB NOT NULL,
                detail_vector BLOB NOT NULL
            )
        """)
        for memory in memories:
            db.execute(
                "INSERT INTO memories VALUES (?, ?, ?, ?, ?, ?)",
                (
                    memory["id"], memory["scope"], memory["summary"], memory["detail"],
                    embedder.encode(memory["summary"]).tobytes(),
                    embedder.encode(memory["detail"]).tobytes(),
                ),
            )


def find(db, vector, *, use_details, scope=None, limit=3):
    sql = "SELECT id, summary, summary_vector, detail_vector FROM memories"
    params = ()
    if scope is not None:
        sql += " WHERE scope = ?"
        params = (scope,)
    hits = []
    for memory_id, summary, summary_blob, detail_blob in db.execute(sql, params):
        score = float(vector @ np.frombuffer(summary_blob, dtype="<f4"))
        if use_details:
            score = max(score, float(vector @ np.frombuffer(detail_blob, dtype="<f4")))
        hits.append(Hit(memory_id, summary, score))
    return sorted(hits, key=lambda hit: (-hit.score, hit.id))[:limit]


def expand(db, memory_id):
    row = db.execute("SELECT detail FROM memories WHERE id = ?", (memory_id,)).fetchone()
    return row[0] if row else None


def exercise(db, cases, embedder):
    totals = {"summary_only": [0, 0], "summary_and_detail": [0, 0], "with_scope": [0, 0]}
    rows = []
    for case in cases:
        started = time.perf_counter()
        vector = embedder.encode(case["query"])
        hits = {
            "summary_only": find(db, vector, use_details=False),
            "summary_and_detail": find(db, vector, use_details=True),
        }
        if "scope" in case:
            hits["with_scope"] = find(db, vector, use_details=True, scope=case["scope"])

        for method, matches in hits.items():
            if case["expected"] is not None:
                totals[method][1] += 1
                totals[method][0] += int(case["expected"] in {hit.id for hit in matches})
            assert all("detail" not in asdict(hit) for hit in matches)
        final_hits = hits.get("with_scope", hits["summary_and_detail"])
        selected = next((hit.id for hit in final_hits if hit.id == case["expected"]), None)
        if selected:
            assert case["evidence"] in expand(db, selected)
        rows.append({
            "query": case["query"],
            "expected": case["expected"],
            "hits": {method: [asdict(hit) for hit in matches] for method, matches in hits.items()},
            "expected_hit_expanded": selected,
            "elapsed_ms": round((time.perf_counter() - started) * 1000, 1),
        })
    return rows, {method: {"hits_at_3": hits, "cases": size} for method, (hits, size) in totals.items()}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--llama-server", type=Path, required=True)
    parser.add_argument("--model", type=Path, required=True)
    parser.add_argument("--projection", type=Path, required=True)
    parser.add_argument("--threads", type=int, choices=(1, 2, 4), default=2)
    args = parser.parse_args()
    fixture = json.loads((PATH / "fixture.json").read_text(encoding="utf-8"))
    with tempfile.TemporaryDirectory(prefix="memory-vector-poc-") as directory:
        scratch = Path(directory)
        database = scratch / "memories.sqlite3"
        with model_server(args.llama_server.resolve(), args.model.resolve(), args.threads, scratch / "model.log") as port:
            embedder = Embedder(port, args.projection.resolve())
            started = time.perf_counter()
            build_index(database, fixture["memories"], embedder)
            indexed_seconds = round(time.perf_counter() - started, 2)
            with closing(sqlite3.connect(database)) as db:
                count = db.execute("SELECT COUNT(*) FROM memories").fetchone()[0]
                assert count == len(fixture["memories"])
                assert expand(db, "unknown-id") is None
                rows, metrics = exercise(db, fixture["cases"], embedder)
        print(json.dumps({
            "memories": count,
            "vector_dimensions": VECTOR_DIMENSIONS,
            "index_seconds": indexed_seconds,
            "retrieval": metrics,
            "cases": rows,
        }, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
