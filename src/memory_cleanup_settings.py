"""Settings-only capability for the game assistant."""
import json
import os
from pathlib import Path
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
