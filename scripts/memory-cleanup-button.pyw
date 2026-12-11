"""Windows button entry point. Exclude this executable action from agent tools."""
import os
from pathlib import Path
import subprocess
import sys
from tkinter import messagebox

if sys.platform == "win32":
    root = Path(__file__).resolve().parents[1]
    sys.path.insert(0, str(root))
    from src.memory_cleanup_settings import read_settings

    config = Path(os.environ["LOCALAPPDATA"]) / "ICTAgent" / "memory-cleanup.json"
    executable = Path(__file__).resolve().with_name("memreduct.exe")
    mode = read_settings(config)["mode"]
    argument = "-clean" if mode == "default" else "-clean:full"
    try:
        subprocess.Popen([str(executable), argument], cwd=executable.parent)
    except OSError as exc:
        messagebox.showerror("内存整理", str(exc))
