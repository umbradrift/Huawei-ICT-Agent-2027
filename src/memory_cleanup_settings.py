"""Settings-only capability for the game assistant."""
import json
import os
from pathlib import Path
import re
import tempfile

DEFAULT = {"mode": "default"}
MODES = ("default", "full")


def read_settings(path):
    try:
        with Path(path).open("rb") as stream:
            data = stream.read(257)
        if len(data) <= 256:
            pairs = json.loads(data, object_pairs_hook=list)
            if pairs in [[("mode", mode)] for mode in MODES]:
                return dict(pairs)
    except (OSError, ValueError, RecursionError):
        pass
    return DEFAULT.copy()


def settings_tool(path):
    """Bind this capability to a host-selected file before exposing it."""
    path = Path(path)

    def set_memory_cleanup_mode(mode):
        if mode not in MODES:
            raise ValueError("mode must be default or full")
        path.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.NamedTemporaryFile(
            mode="w", encoding="utf-8", dir=path.parent, delete=False
        ) as stream:
            temporary = Path(stream.name)
        try:
            temporary.write_text(json.dumps({"mode": mode}) + "\n", encoding="utf-8")
            os.replace(temporary, path)
        finally:
            temporary.unlink(missing_ok=True)
        return {"mode": mode}

    return set_memory_cleanup_mode


class CleanupSettings:
    """Read-only manual and a single host-bound settings write capability."""

    def __init__(self, path, manual):
        self.path = Path(path)
        self._manual = Path(manual)
        self._write = settings_tool(self.path)

    def call(self, tool, arguments):
        if tool == "read_cleanup_manual" and arguments == {}:
            return self._manual.read_text(encoding="utf-8")
        if tool == "set_memory_cleanup_mode" and arguments.keys() == {"mode"}:
            return self._write(arguments["mode"])
        raise ValueError("未知的内存参数操作。")

    @staticmethod
    def requested_mode(text):
        normalized = text.strip().casefold()
        matches = set()
        if re.search(r"\bdefault\b|默认|普通", normalized):
            matches.add("default")
        if re.search(r"\bfull\b|全量", normalized):
            matches.add("full")
        if len(matches) != 1 or any(word in normalized for word in ("不要", "别", "不改")):
            raise ValueError("请明确要求切换为普通清理或全量清理。")
        return matches.pop()
