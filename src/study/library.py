"""User-selected snapshots and separately approved coursework deadlines."""
from contextlib import closing, contextmanager
from datetime import date, datetime
from hashlib import sha256
from pathlib import Path
import re
import sqlite3

from ..file_insights import fold
from .office import read_text


def deadlines(text, today=None):
    """Yield explicit dates near assignment clues. Never silently infer next semester."""
    today = today or date.today()
    pattern = re.compile(r"(?<![\d./-])(?:(\d{4})[年./-])?(\d{1,2})[月./-](\d{1,2})日?(?!\d)"
                         r"(?:[ T]*(\d{1,2})[:：](\d{2}))?")
    found = set()
    for line in text.splitlines():
        if not re.search("截止|提交|上交|作业|交卷|due|deadline", line, re.I):
            continue
        for match in pattern.finditer(line):
            y, m, d, h, minute = match.groups()
            try:
                when = datetime(int(y or today.year), int(m), int(d), int(h or 0), int(minute or 0))
            except ValueError:
                continue
            stamp = when.isoformat(" ", timespec="minutes") if h else when.date().isoformat()
            excerpt = line[max(0, match.start()-90):match.end()+90].strip()
            item = (stamp, excerpt, not y)
            if item not in found:
                yield item
                found.add(item)
            if len(found) >= 60:
                return


def valid_due(text):
    try:
        if len(text) == 10:
            return date.fromisoformat(text).isoformat()
        return datetime.strptime(text, "%Y-%m-%d %H:%M").isoformat(" ", timespec="minutes")
    except ValueError:
        raise ValueError("请填本地日期 YYYY-MM-DD，可附加 HH:MM。") from None


class Library:
    def __init__(self, path):
        self.path = path
        with self.db() as db:
            db.executescript("""
                CREATE TABLE IF NOT EXISTS documents(
                    id INTEGER PRIMARY KEY AUTOINCREMENT, course TEXT, path TEXT, digest TEXT,
                    body TEXT, added TEXT DEFAULT CURRENT_TIMESTAMP, UNIQUE(course,path));
                CREATE TABLE IF NOT EXISTS tasks(
                    id INTEGER PRIMARY KEY AUTOINCREMENT, course TEXT, due TEXT, title TEXT,
                    done INTEGER DEFAULT 0, UNIQUE(course,due,title));
            """)

    @contextmanager
    def db(self):
        with closing(sqlite3.connect(self.path)) as db, db:
            db.execute("PRAGMA secure_delete=ON")
            yield db

    def add(self, course, paths, files, check=lambda: None):
        course = course.strip()
        if not 1 <= len(course) <= 60:
            raise ValueError("请输入课程或资料分组名，最多 60 字。")
        rows = []
        size = 0
        for raw in paths:
            check()
            path = Path(raw).absolute()
            data = files[path.name]
            body = read_text(path.name, data)
            size += len(body)
            if size > 2_000_000:
                raise ValueError("单次索引上限 200 万字，请分批。")
            rows.append((course, str(path), sha256(data).hexdigest(), body))
        with self.db() as db:
            db.executemany("""INSERT INTO documents(course,path,digest,body) VALUES(?,?,?,?)
                ON CONFLICT(course,path) DO UPDATE SET digest=excluded.digest,body=excluded.body,
                added=CURRENT_TIMESTAMP""", rows)
            count, total = db.execute("SELECT count(*),sum(length(body)) FROM documents").fetchone()
            if count > 500 or (total or 0) > 12_000_000:
                raise ValueError("本机资料库最多 500 份、1200 万字，请先移除旧索引。")
            check()
        return len(rows)

    def search(self, query="", course=""):
        words = list(dict.fromkeys(fold(query).split()))
        matches = []
        with self.db() as db:
            for key, group, path, stamp, body, digest in db.execute(
                "SELECT id,course,path,added,body,digest FROM documents WHERE ?='' OR course=? ORDER BY id DESC",
                (course, course)
            ):
                content = fold(body)
                source = fold(group+" "+Path(path).name)
                if any(w not in content and w not in source for w in words):
                    continue
                start = min((content.index(w) for w in words if w in content), default=0)
                score = sum(min(content.count(w), 15) + 20*(w in source) for w in words)
                matches.append((score, key, group, path, stamp, content[max(start-70, 0):start+200], digest))
        return sorted(matches, reverse=True)

    def body(self, row):
        with self.db() as db:
            found = db.execute("SELECT body FROM documents WHERE id=? AND digest=?", (row[1], row[-1])).fetchone()
        if not found:
            raise ValueError("索引已变化，请重新检索。")
        return found[0]

    def remove(self, row):
        with self.db() as db:
            if not db.execute("DELETE FROM documents WHERE id=? AND digest=?", (row[1], row[-1])).rowcount:
                raise ValueError("索引已变化，请刷新。")

    def add_task(self, course, due, title):
        course, title = course.strip(), title.strip()
        if not 1 <= len(course) <= 60 or not 1 <= len(title) <= 300:
            raise ValueError("课程名限 1–60 字，事项限 1–300 字。")
        with self.db() as db:
            if not db.execute("INSERT OR IGNORE INTO tasks(course,due,title) VALUES(?,?,?)",
                              (course, valid_due(due.strip()), title)).rowcount:
                raise ValueError("该事项已经存在。")

    def tasks(self):
        with self.db() as db:
            return db.execute("SELECT id,course,due,title,done FROM tasks ORDER BY done,due,id").fetchall()

    def change(self, row, delete=False):
        with self.db() as db:
            stmt = "DELETE FROM tasks" if delete else "UPDATE tasks SET done=1-done"
            if not db.execute(stmt+" WHERE id=? AND done=?", (row[0], row[-1])).rowcount:
                raise ValueError("待办已变化，请刷新。")
