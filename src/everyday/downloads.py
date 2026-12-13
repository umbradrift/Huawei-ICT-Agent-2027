"""User-started queue with transactional partial chunks and version-bound range requests."""

import json
import re
import sqlite3
from contextlib import closing, contextmanager
from hashlib import sha256
from pathlib import Path
from time import monotonic
from urllib.parse import unquote, urlsplit
from uuid import uuid4

from ..assistant.catalog import Context
from ..assistant.outputs import LIMIT, publish, verified_files
from ..assistant.transfer import checked_url, connection
from ..disk_space import root_path


def category(url):
    ext = Path(unquote(urlsplit(url).path)).suffix.lower()
    for label, extensions in (
        ("图片", ".png .jpg .jpeg .webp .bmp"),
        ("文档", ".docx .pdf .pptx .xlsx .txt"),
        ("影音", ".mp3 .wav .mp4 .mkv .mov"),
        ("压缩包", ".zip .7z .rar .gz"),
        ("安装包", ".exe .msi .msix"),
    ):
        if ext in extensions.split():
            return label
    return "其他"


def archive_name(url,digest):
    name = Path(unquote(urlsplit(url).path)).name
    stem = re.sub(r"[^a-zA-Z0-9一-鿿_-]+","_",name).strip("_")[:70] or "file"
    return f"{category(url)}/{digest[:10]}-{stem}.download"


class Downloads:
    def __init__(self, path):
        self.path = path
        with self.db() as db:
            db.executescript("""
                CREATE TABLE IF NOT EXISTS jobs(
                    id TEXT PRIMARY KEY, url TEXT, folder TEXT, expected TEXT, status TEXT,
                    tag TEXT DEFAULT '', total INTEGER, received INTEGER DEFAULT 0,
                    digest TEXT, receipt TEXT, token TEXT);
                CREATE TABLE IF NOT EXISTS chunks(job TEXT, pos INTEGER, data BLOB, PRIMARY KEY(job,pos));
            """)

    @contextmanager
    def db(self):
        with closing(sqlite3.connect(self.path)) as db, db:
            db.row_factory = sqlite3.Row
            yield db

    def add(self, url, folder, expected=""):
        parts = checked_url(url)
        expected = expected.strip().lower()
        if parts.query or "?" in url or expected and not re.fullmatch("[a-f0-9]{64}", expected):
            raise ValueError("队列仅保存不含查询参数的公开直链。可选 SHA-256 为 64 位十六进制。")
        folder = str(root_path(folder))
        with self.db() as db:
            db.execute("BEGIN IMMEDIATE")
            if db.execute(
                "SELECT 1 FROM jobs WHERE url=? OR (expected<>'' AND expected=?)", (url, expected)
            ).fetchone():
                raise ValueError("该地址或校验值已在队列中。")
            key = uuid4().hex
            db.execute(
                "INSERT INTO jobs(id,url,folder,expected,status) VALUES(?,?,?,?,'queued')",
                (key, url, folder, expected),
            )
        return key

    def rows(self):
        with self.db() as db:
            return [dict(r) for r in db.execute("SELECT * FROM jobs ORDER BY rowid")]

    def remove(self, key):
        with self.db() as db:
            if not db.execute("DELETE FROM jobs WHERE id=? AND status!='running'", (key,)).rowcount:
                raise ValueError("请先暂停任务。")
            db.execute("DELETE FROM chunks WHERE job=?", (key,))

    def recover(self, key):
        """After a crash, invalidate the prior lease. Never overwrite a possible publication."""
        with self.db() as db:
            row = db.execute("SELECT * FROM jobs WHERE id=? AND status='running'", (key,)).fetchone()
            if not row:
                raise ValueError("没有中断记录。")
            possible = Path(row["folder"]) / ("ICT-" + row["token"])
            if possible.exists():
                raise ValueError(f"已有可能完成的副本，请先人工核对 {possible}")
            self._update(db, key, row["token"], status="paused")

    @staticmethod
    def _update(db, key, token, **values):
        sql = ",".join(k + "=?" for k in values)
        if not db.execute(
            f"UPDATE jobs SET {sql} WHERE id=? AND token=? AND status='running'",
            (*values.values(), key, token),
        ).rowcount:
            raise ValueError("下载记录已由另一窗口更新。")

    def run(self, key, stop, connect=connection):
        token = uuid4().hex
        with self.db() as db:
            if not db.execute(
                """UPDATE jobs SET token=?,status='running'
                    WHERE id=? AND status IN ('queued','paused','failed')""",
                (token, key),
            ).rowcount:
                raise ValueError("请先选中等待、暂停或失败的任务。")
            job = dict(db.execute("SELECT * FROM jobs WHERE id=?", (key,)).fetchone())
        try:
            self._receive(job, stop, connect)
        except Exception as exc:
            with self.db() as db:
                db.execute(
                    "UPDATE jobs SET status=? WHERE id=? AND token=? AND status='running'",
                    ("paused" if isinstance(exc, InterruptedError) else "failed", key, token),
                )
            if not isinstance(exc, InterruptedError):
                raise

    def _receive(self, job, stop, connect):
        key, token, pos = job["id"], job["token"], job["received"]
        headers = {"Accept-Encoding": "identity"}
        if pos and job["tag"] and pos < job["total"]:
            headers.update({"Range": f"bytes={pos}-", "If-Range": job["tag"]})
        if stop():
            raise InterruptedError()
        with connect(job["url"], headers) as response:
            tag = response.getheader("ETag", "")
            if not re.fullmatch(r'"[!#-~]{1,200}"', tag):
                tag = ""
            length = int(response.getheader("Content-Length", "0"))
            if response.getheader("Content-Encoding", "identity") != "identity" or not 0 < length <= LIMIT:
                raise ValueError("需要已知长度且未超过 128 MiB 的原始文件。")
            if response.status == 206:
                if (
                    "Range" not in headers
                    or tag != job["tag"]
                    or pos + length != job["total"]
                    or response.getheader("Content-Range") != f"bytes {pos}-{job['total'] - 1}/{job['total']}"
                ):
                    raise ValueError("文件版本或范围不一致，不能拼接。移除后可重新下载。")
            elif response.status == 200:
                pos = 0
                with self.db() as db:
                    self._update(db, key, token, received=0, total=length, tag=tag)
                    db.execute("DELETE FROM chunks WHERE job=?", (key,))
            else:
                raise ValueError("服务器未直接提供文件，未跟随重定向。")
            total, deadline = pos + length, monotonic() + 180
            while pos < total:
                if stop() or monotonic() > deadline:
                    raise InterruptedError()
                block = response.read(min(512 * 1024, total - pos))
                if not block or pos + len(block) > total:
                    raise ValueError("下载长度不符。")
                with self.db() as db:
                    self._update(db, key, token, received=pos + len(block))
                    db.execute("INSERT INTO chunks VALUES(?,?,?)", (key, pos, block))
                pos += len(block)
        with self.db() as db:
            db.execute("BEGIN IMMEDIATE")
            self._update(db, key, token, received=pos)
            data = bytearray()
            for offset, chunk in db.execute("SELECT pos,data FROM chunks WHERE job=? ORDER BY pos", (key,)):
                if offset != len(data) or len(data) + len(chunk) > total:
                    raise ValueError("缓存分段异常。")
                data.extend(chunk)
            digest = sha256(data).hexdigest()
            if len(data) != total or job["expected"] and digest != job["expected"]:
                raise ValueError("内容校验失败，未发布。")
            receipt = None
            for (other,) in db.execute(
                "SELECT receipt FROM jobs WHERE digest=? AND folder=?", (digest, job["folder"])
            ):
                try:
                    candidate = json.loads(other)
                    verified_files(candidate)
                    receipt = candidate
                    break
                except (OSError, ValueError, KeyError, TypeError):
                    continue
            status = "duplicate" if receipt else "done"
            if not receipt:
                ctx = Context(self.path.parent, destination=job["folder"], token=token, cancel=stop)
                result = publish(ctx, {archive_name(job["url"],digest): data}, "下载完成")
                if result.status != "ok":
                    raise ValueError("输出未通过校验，请核对 ICT-" + token)
                receipt = result.receipt
            self._update(db, key, token, status=status, digest=digest, receipt=json.dumps(receipt))
            db.execute("DELETE FROM chunks WHERE job=?", (key,))
