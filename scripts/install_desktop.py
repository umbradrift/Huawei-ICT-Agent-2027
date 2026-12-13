"""Install an isolated, versioned copy for this Windows user. Never touch ICTAgent data."""
import argparse
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
from uuid import uuid4

ROOT = Path(__file__).resolve().parents[1]
MARKER = "ICTAgent-desktop-v1"


def sources(root):
    for folder,types in [("src",{".py",".json"}),("docs/game-knowledge",{".md",".json"})]:
        for path in sorted((root/folder).rglob("*")):
            if path.suffix.lower() in types and path.is_file() and "__pycache__" not in path.parts:
                yield path.relative_to(root)
    for item in ("docs/memory-cleanup-settings.md","scripts/memory-cleanup-button.pyw",
                 "requirements-assistant.txt","requirements-desktop.txt","requirements-browser.txt"):
        yield Path(item)


def copy_sources(root,target):
    hashes = {}
    for rel in sources(root):
        src = root/rel
        if src.is_symlink() or not src.resolve().is_relative_to(root.resolve()):
            raise ValueError("Source contains external links")
        dest = target/rel
        dest.parent.mkdir(parents=True,exist_ok=True)
        shutil.copyfile(src,dest)
        hashes[rel.as_posix()] = sha256(src.read_bytes()).hexdigest()
        if hashes[rel.as_posix()]!=sha256(dest.read_bytes()).hexdigest():
            raise OSError("Copy verification failed")
    (target/"files.json").write_text(json.dumps(hashes),encoding="utf8")


def guarded(folder):
    if folder.is_symlink() or getattr(folder,"is_junction",lambda:False)():
        raise ValueError("Use a regular installation directory")
    if folder.exists() and (not (folder/"managed.txt").is_file()
                            or (folder/"managed.txt").read_text()!=MARKER):
        raise ValueError("Not a managed installation")


def switch(home,release):
    if not re.fullmatch("v[0-9a-f]{32}",release) or not (home/release/"files.json").is_file():
        raise ValueError("Missing release")
    pending = home/("launch-"+uuid4().hex+".tmp")
    pending.write_text('@echo off\ncd /d "%~dp0'+release+'"\nif errorlevel 1 exit /b 1\n'
                       'start "" ".venv\\Scripts\\pythonw.exe" -m src.game_capture_app\n',encoding="ascii")
    os.replace(pending,home/"Launch.cmd")


def install(home,browser=False):
    guarded(home)
    if not home.exists():
        home.mkdir()
        (home/"managed.txt").write_text(MARKER)
    release = home/("v"+uuid4().hex)
    release.mkdir()
    try:
        copy_sources(ROOT,release)
        subprocess.run([sys.executable,"-m","venv",str(release/".venv")],check=True)
        python = release/".venv/Scripts/python.exe"
        def run(*args):
            subprocess.run([str(python),*args],check=True,cwd=release)
        run("-m","pip","install","-r","requirements-assistant.txt")
        if browser:
            run("-m","pip","install","-r","requirements-browser.txt")
            run("-m","playwright","install","chromium")
        run("-m","pip","check")
        run("-c","import tkinter, src.game_capture_app, src.desk.dashboard; "
            "from src.assistant.builtin import build; print(len(build().tools),'tools ready')")
        switch(home,release.name)
    except Exception:
        shutil.rmtree(release,ignore_errors=True)
        raise
    print("Installed:",home/"Launch.cmd")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--browser",action="store_true")
    parser.add_argument("--uninstall",action="store_true")
    args = parser.parse_args()
    if sys.platform!="win32" or sys.version_info<(3,11) or sys.maxsize<2**32:
        parser.error("Requires 64-bit Python 3.11+ on Windows")
    home = Path(os.environ["LOCALAPPDATA"])/"ICTAgentDesktop"
    if args.uninstall:
        guarded(home)
        if home.exists() and input(f"Remove app versions in {home}? Type REMOVE to confirm: ")=="REMOVE":
            for path in home.iterdir():
                if re.fullmatch("v[0-9a-f]{32}",path.name) and (path/"files.json").is_file():
                    if path.is_symlink() or getattr(path,"is_junction",lambda:False)():
                        raise ValueError("Unexpected link in releases")
                    shutil.rmtree(path)
            (home/"Launch.cmd").unlink(missing_ok=True)
            if set(home.iterdir())=={home/"managed.txt"}:
                (home/"managed.txt").unlink()
                home.rmdir()
            print("Application removed. Local user data retained.")
        return
    install(home,args.browser)
    os.startfile(str(home/"Launch.cmd"))


if __name__=="__main__":
    main()
