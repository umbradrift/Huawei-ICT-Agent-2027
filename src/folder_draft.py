"""Persistent folder previews. Only the host UI can apply a draft."""
from contextlib import closing
from hashlib import sha256
import json
import os
from pathlib import Path, PureWindowsPath
import sqlite3
import stat

from . import file_changes as changes
from .file_agent import _checked_path, _identity


def _relative(value):
    path = PureWindowsPath(value)
    if (path.anchor or not path.parts or any(
        part in (".", "..") or part.endswith((".", " ")) or
        any(ord(c) < 32 or c in '<>:"|?*' for c in part) or
        PureWindowsPath(part).is_reserved()
        for part in path.parts
    )):
        raise ValueError("Expected a valid relative Windows path")
    return path.as_posix()


class FolderDraft:
    def __init__(self, database):
        self.database = Path(database).resolve()

    @classmethod
    def capture(cls, root, database):
        draft = cls(database)
        root = Path(root).resolve(strict=True)
        if not root.is_dir() or draft.database.is_relative_to(root):
            raise ValueError("Use a directory root and keep the draft database outside it")
        entries = {}
        skipped = []
        remaining = 50_000
        for directory, dirs, files in os.walk(root, onerror=lambda exc: skipped.append(str(exc))):
            remaining -= 1 + len(dirs) + len(files)
            if remaining < 0:
                raise ValueError("整理范围超过 50000 项，请选择更小的目录")
            parent = Path(directory)
            supported = []
            for name in sorted(dirs + files):
                path = parent / name
                try:
                    info = _checked_path(root, path)
                except OSError as exc:
                    skipped.append(str(exc))
                    continue
                relative = path.relative_to(root).as_posix()
                if stat.S_ISDIR(info.st_mode):
                    supported.append(name)
                    entries[relative] = None
                elif stat.S_ISREG(info.st_mode):
                    entries[relative] = list(_identity(info))
            dirs[:] = supported
        with closing(sqlite3.connect(draft.database)) as db, db:
            db.execute("CREATE TABLE draft (root TEXT, entries TEXT, skipped TEXT, steps TEXT, cursor INT, status TEXT)")
            db.execute("INSERT INTO draft VALUES (?, ?, ?, '[]', 0, 'editable')",
                       (str(root), json.dumps(entries), json.dumps(skipped)))
        return draft

    @staticmethod
    def _read(db):
        root, entries, skipped, steps, cursor, status = db.execute(
            "SELECT root, entries, skipped, steps, cursor, status FROM draft"
        ).fetchone()
        return Path(root), json.loads(entries), json.loads(skipped), json.loads(steps), cursor, status

    @staticmethod
    def _revision(root, entries, steps, cursor):
        payload = [str(root), entries, steps[:cursor]]
        return sha256(json.dumps(payload, sort_keys=True).encode()).hexdigest()

    @staticmethod
    def _tree(entries, steps):
        tree = dict(entries)
        for batch in steps:
            for source, target in batch:
                for parent in changes.parents(target):
                    tree.setdefault(parent, None)
                tree[target] = tree.pop(source)
        return tree

    def preview(self):
        with closing(sqlite3.connect(self.database)) as db:
            root, entries, skipped, steps, cursor, status = self._read(db)
            recorded = db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='receipt'").fetchone()
            done = db.execute("SELECT done FROM receipt").fetchone()[0] if recorded else None
        revision = self._revision(root, entries, steps, cursor)
        visible = steps[:cursor]
        if done is not None and status in ("applying", "reverting"):
            active = [(_relative(s), _relative(t)) for batch in visible for s, t in batch]
            rows, _ = changes.plan(entries, active)
            try:
                done = changes.recover_count(root, rows, done, status)
            except (OSError, ValueError):
                skipped.append("最近一次移动状态不确定，请检查文件。")
        if done is not None and status != "editable":
            visible = [[m for batch in visible for m in batch][:done]] if done else []
        tree = self._tree(entries, visible)
        return {"root": str(root), "entries": [
            {"path": path, "kind": "directory" if identity is None else "file"}
            for path, identity in sorted(tree.items())
        ], "skipped": skipped, "steps": visible, "cursor": len(visible) if status != "editable" else cursor,
                "recoverable": bool(recorded and status != "rolled_back"),
                "can_redo": cursor < len(steps), "status": status,
                "revision": revision}

    def stage_moves(self, moves):
        """Stage one ordered batch of file moves or renames including any required new destination folders."""
        batch = [(_relative(move["source"]), _relative(move["target"])) for move in moves]
        if not batch:
            raise ValueError("Expected at least one move")
        with closing(sqlite3.connect(self.database)) as db, db:
            db.execute("BEGIN IMMEDIATE")
            _, entries, _, steps, cursor, status = self._read(db)
            if status != "editable":
                raise ValueError("Capture a new snapshot before planning more changes")
            tree = self._tree(entries, steps[:cursor])
            keys = {path.casefold() for path in tree}
            if len(keys) != len(tree):
                raise ValueError("Case-sensitive name collisions are unsupported")
            for source, target in batch:
                if source not in tree or tree[source] is None:
                    raise ValueError(f"Expected an existing file: {source}")
                for parent in changes.parents(target):
                    if parent.casefold() in keys and (parent not in tree or tree[parent] is not None):
                        raise ValueError(f"目录名冲突：{parent}")
                    if parent not in tree and parent in entries:
                        raise ValueError("不能将已移动的文件路径复用为目录")
                    keys.add(parent.casefold())
                    tree[parent] = None
                if target.casefold() in keys:
                    raise ValueError(f"Target exists: {target}")
                keys.remove(source.casefold())
                keys.add(target.casefold())
                tree[target] = tree.pop(source)
            db.execute("UPDATE draft SET steps=?, cursor=?", (json.dumps(steps[:cursor] + [batch]), cursor + 1))
        return self.preview()

    def moves_for_rule(self, directory="", suffix="", destination=None, prefix="", replace=None):
        """Move by extension and rename with a prefix or literal substitution."""
        if replace is not None and (not isinstance(replace, list) or len(replace) != 2
                                    or not all(isinstance(value, str) for value in replace)
                                    or not replace[0]):
            raise ValueError("Replacement requires a nonempty literal and replacement text")
        if not all(isinstance(value, str) for value in (directory, suffix, prefix)):
            raise ValueError("Expected text filters")
        if suffix and not suffix.startswith("."):
            raise ValueError("Suffix must start with a dot")
        directory = _relative(directory) if directory else "."
        target_directory = (_relative(destination) if destination else "."
                            ) if destination is not None else directory
        moves = []
        for item in self.preview()["entries"]:
            source = PureWindowsPath(item["path"])
            if (item["kind"] != "file" or source.parent.as_posix() != directory
                    or (suffix and source.suffix.casefold() != suffix.casefold())):
                continue
            name = prefix + (source.stem.replace(*replace) if replace else source.stem)
            target = (PureWindowsPath(target_directory) / (name + source.suffix)).as_posix()
            if target != item["path"]:
                moves.append({"source": item["path"], "target": target})
        return moves

    def stage_rule(self, *args, **kwargs):
        return self.stage_moves(self.moves_for_rule(*args, **kwargs))

    def step(self, direction):
        if direction not in (-1, 1):
            raise ValueError("Expected undo (-1) or redo (1)")
        with closing(sqlite3.connect(self.database)) as db, db:
            db.execute("BEGIN IMMEDIATE")
            _, _, _, steps, cursor, status = self._read(db)
            if status != "editable":
                raise ValueError("The draft is no longer editable")
            db.execute("UPDATE draft SET cursor=?", (min(len(steps), max(0, cursor + direction)),))
        return self.preview()

    def organize(self, directory=""):
        from .file_groups import organize
        return organize(self.preview()["entries"], _relative(directory) if directory else "")

    def apply(self, revision):
        return self._execute(revision, reverse=False)

    def rollback(self, revision):
        return self._execute(revision, reverse=True)

    def _execute(self, revision, reverse):
        with closing(sqlite3.connect(self.database)) as db, db:
            db.execute("BEGIN IMMEDIATE")
            root, entries, _, steps, cursor, status = self._read(db)
            if revision != self._revision(root, entries, steps, cursor) or not cursor:
                raise ValueError("草稿已变化或没有可应用步骤")
            if reverse and status not in ("applied", "applying", "interrupted", "reverting"):
                raise ValueError("没有可撤销的操作")
            if not reverse and status != "editable":
                raise ValueError("草稿已处理")
            active = [(_relative(s), _relative(t)) for batch in steps[:cursor] for s, t in batch]
            rows, folders = changes.plan(entries, active)
            if not reverse:
                changes.initialize(db, root, rows, folders, revision)
            return changes.execute(db, root, rows, revision, status, reverse)

    def call(self, tool_name, arguments):
        if tool_name == "preview_folder":
            return self.preview()
        if tool_name == "stage_file_moves":
            return self.stage_moves(**arguments)
        if tool_name == "file_companions":
            from .file_groups import companions
            return companions(self.preview()["entries"], _relative(arguments["source"]))
        if tool_name == "stage_organize":
            return self.stage_moves(self.organize(**arguments))
        if tool_name == "stage_folder_rule":
            return self.stage_rule(**arguments)
        if tool_name == "undo_folder_step":
            return self.step(-1)
        if tool_name == "redo_folder_step":
            return self.step(1)
        raise ValueError("Unknown draft tool")
