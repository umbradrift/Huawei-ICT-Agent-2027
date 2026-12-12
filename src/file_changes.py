"""Host-only, no-overwrite moves. The persisted cursor identifies the last completed move."""
import json
import os
from pathlib import PurePosixPath
import stat

from .file_agent import _checked_path, _identity


def parents(name):
    return [str(p) for p in reversed(PurePosixPath(name).parents) if p != PurePosixPath(".")]


def check_file(root, relative, expected):
    info = _checked_path(root, root / relative)
    if not stat.S_ISREG(info.st_mode) or list(_identity(info)) != expected:
        raise ValueError(f"文件已变化，停止操作：{relative}")


def check_empty(root, target):
    path = root / target
    if not stat.S_ISDIR(_checked_path(root, path.parent).st_mode):
        raise ValueError("目标目录不可用")
    if any(p.name.casefold() == path.name.casefold() for p in path.parent.iterdir()):
        raise FileExistsError(f"目标已被占用：{target}")


def preflight(root, rows, new_dirs=()):
    vacant = set()
    placed = {}
    for folder in new_dirs:
        if str(PurePosixPath(folder).parent) not in new_dirs:
            check_empty(root, folder)
    for source, target, identity in rows:
        if source not in placed:
            check_file(root, source, identity)
        elif placed.pop(source) != identity:
            raise ValueError("移动顺序与文件记录不一致")
        vacant.add(source)
        if target not in vacant and str(PurePosixPath(target).parent) not in new_dirs:
            check_empty(root, target)
        placed[target] = identity
        vacant.discard(target)


def plan(entries, active):
    tree, rows, folders = dict(entries), [], {}
    for source, target in active:
        identity = tree.pop(source)
        if not identity or target in tree:
            raise ValueError("草稿与原目录不一致")
        for folder in parents(target):
            if folder not in tree:
                folders[folder] = None
                tree[folder] = None
            elif tree[folder] is not None:
                raise ValueError("不能将文件作为文件夹")
        tree[target] = identity
        rows.append((source, target, identity))
    return rows, folders


def save_cursor(db, count, state):
    db.execute("UPDATE receipt SET done=?", (count,))
    db.execute("UPDATE draft SET status=?", (state,))
    db.commit()


def move(root, source, target, identity):
    check_file(root, source, identity)
    check_empty(root, target)
    if os.name == "nt":
        os.rename(root / source, root / target)
    else:
        os.link(root / source, root / target)
        (root / source).unlink()


def initialize(db, root, rows, folders, revision):
    preflight(root, rows, folders)
    db.execute("CREATE TABLE receipt (revision TEXT, done INTEGER, folders TEXT, root_id TEXT)")
    db.execute("INSERT INTO receipt VALUES (?, 0, ?, ?)",
               (revision, json.dumps(folders), json.dumps(_identity(_checked_path(root, root))[:2])))
    save_cursor(db, 0, "applying")


def recover_count(root, rows, count, state):
    # A process exit can fall between the filesystem rename and SQLite commit.
    if state == "applying" and count < len(rows):
        source, target, identity = rows[count]
        if not os.path.lexists(root / source):
            check_file(root, target, identity)
            return count + 1
    if state == "reverting" and count:
        source, target, identity = rows[count-1]
        if not os.path.lexists(root / target):
            check_file(root, source, identity)
            return count - 1
    return count


def execute(db, root, rows, revision, state, reverse):
    saved, count, dirs, root_id = db.execute("SELECT * FROM receipt").fetchone()
    if saved != revision or list(_identity(_checked_path(root, root))[:2]) != json.loads(root_id):
        raise ValueError("根目录或整理记录已变化")
    dirs = json.loads(dirs)
    allowed = {parent for _, target, _ in rows for parent in parents(target)}
    if type(count) is not int or not 0 <= count <= len(rows) or set(dirs) - allowed:
        raise ValueError("整理记录不一致，无法继续")
    if reverse:
        count = recover_count(root, rows, count, state)
        rows = [(t, s, i) for s, t, i in reversed(rows[:count])]
        preflight(root, rows)
        save_cursor(db, count, "reverting")
    completed, failure, retained = [], None, []
    source, target = "", ""
    try:
        if not reverse:
            for folder in dirs:
                target = folder
                check_empty(root, folder)
                (root / folder).mkdir()
                dirs[folder] = _identity(_checked_path(root, root / folder))[:2]
                db.execute("UPDATE receipt SET folders=?", (json.dumps(dirs),))
                db.commit()
        for source, target, identity in rows:
            move(root, source, target, identity)
            count += -1 if reverse else 1
            save_cursor(db, count, "reverting" if reverse else "applying")
            completed.append([source, target])
            check_file(root, target, identity)
    except (OSError, ValueError) as exc:
        failure = dict(source=source, target=target, error=str(exc))
    if reverse and not failure:
        for folder, expected in reversed(dirs.items()):
            if not expected or not os.path.lexists(root / folder):
                continue
            try:
                if list(_identity(_checked_path(root, root / folder))[:2]) != expected:
                    raise ValueError
                (root / folder).rmdir()  # only our own empty folders
            except (OSError, ValueError):
                retained.append(folder)
    status = ("rolled_back" if reverse else "applied") if not failure else "interrupted"
    save_cursor(db, count, status)
    return dict(completed=completed, failure=failure, retained=retained)
