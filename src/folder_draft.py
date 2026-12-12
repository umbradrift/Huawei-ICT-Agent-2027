"""Persistent folder previews. Only the host UI can apply a draft."""
from contextlib import closing
from hashlib import sha256
import json
import os
from pathlib import Path, PureWindowsPath
import sqlite3
import stat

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
        for directory, dirs, files in os.walk(root, onerror=lambda exc: skipped.append(str(exc))):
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
    def _revision(steps, cursor):
        return sha256(json.dumps(steps[:cursor]).encode()).hexdigest()

    @staticmethod
    def _tree(entries, steps):
        tree = dict(entries)
        for batch in steps:
            for source, target in batch:
                tree[target] = tree.pop(source)
        return tree

    def preview(self):
        with closing(sqlite3.connect(self.database)) as db:
            root, entries, skipped, steps, cursor, status = self._read(db)
        tree = self._tree(entries, steps[:cursor])
        return {"root": str(root), "entries": [
            {"path": path, "kind": "directory" if identity is None else "file"}
            for path, identity in sorted(tree.items())
        ], "skipped": skipped, "steps": steps[:cursor], "cursor": cursor,
                "can_redo": cursor < len(steps), "status": status,
                "revision": self._revision(steps, cursor)}

    def stage_moves(self, moves):
        """Stage one ordered batch of file moves or renames between existing folders."""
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
                parent = str(PureWindowsPath(target).parent).replace("\\", "/")
                if source not in tree or tree[source] is None:
                    raise ValueError(f"Expected an existing file: {source}")
                if target.casefold() in keys or (parent != "." and
                                                (parent not in tree or tree[parent] is not None)):
                    raise ValueError(f"Target exists or its parent is unavailable: {target}")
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

    def apply(self, revision):
        """Host-only entry point, after a user clicks the confirmation control."""
        with closing(sqlite3.connect(self.database)) as db, db:
            db.execute("BEGIN IMMEDIATE")
            root, entries, _, steps, cursor, status = self._read(db)
            if status != "editable" or not cursor:
                raise ValueError("No editable changes to apply")
            if revision != self._revision(steps, cursor):
                raise ValueError("The draft changed after preview. Refresh and confirm again.")
            active = [move for batch in steps[:cursor] for move in batch]
            expected = dict(entries)
            vacated = set()
            for source, target in active:
                identity = expected.pop(source)
                if source in entries and source not in vacated:
                    self._verify_file(root, source, identity)
                self._verify_target(root, target, check_exists=target not in vacated)
                expected[target] = identity
                vacated.add(source)
            db.execute("UPDATE draft SET status='applying'")

        completed = []
        expected = dict(entries)
        failure = None
        for source, target in active:
            try:
                identity = expected[source]
                self._verify_file(root, source, identity)
                self._verify_target(root, target)
                # Windows rename fails if the destination exists. Elsewhere link
                # creation is exclusive, preserving the same no-overwrite contract.
                if os.name == "nt":
                    os.rename(root / source, root / target)
                else:
                    os.link(root / source, root / target)
                    (root / source).unlink()
            except (OSError, ValueError) as exc:
                failure = {"source": source, "target": target, "error": str(exc)}
                break
            expected[target] = expected.pop(source)
            completed.append({"source": source, "target": target})
        with closing(sqlite3.connect(self.database)) as db, db:
            db.execute("UPDATE draft SET status=?", ("applied" if failure is None else "interrupted",))
        return {"completed": completed, "failure": failure}

    @staticmethod
    def _verify_file(root, relative, expected):
        info = _checked_path(root, root / relative)
        if not stat.S_ISREG(info.st_mode) or list(_identity(info)) != expected:
            raise ValueError(f"File changed since capture: {relative}")

    @staticmethod
    def _verify_target(root, relative, *, check_exists=True):
        path = root / relative
        if not stat.S_ISDIR(_checked_path(root, path.parent).st_mode):
            raise ValueError(f"Destination parent is unavailable: {relative}")
        if check_exists and any(item.name.casefold() == path.name.casefold()
                                for item in path.parent.iterdir()):
            raise FileExistsError(f"Destination exists: {relative}")

    def call(self, tool_name, arguments):
        if tool_name == "preview_folder":
            return self.preview()
        if tool_name == "stage_file_moves":
            return self.stage_moves(**arguments)
        if tool_name == "stage_folder_rule":
            return self.stage_rule(**arguments)
        if tool_name == "undo_folder_step":
            return self.step(-1)
        if tool_name == "redo_folder_step":
            return self.step(1)
        raise ValueError("Unknown draft tool")
