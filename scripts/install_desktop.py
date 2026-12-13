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


def verify(home,release):
    if not re.fullmatch("v[0-9a-f]{32}",release):
        raise ValueError("Invalid release name")
    path = home/release
    def ordinary(p):
        if p.is_symlink() or getattr(p.lstat(),"st_file_attributes",0) & 0x400:
            raise ValueError("Unexpected link in release")
    ordinary(path)
    manifest = path/"files.json"
    ordinary(manifest)
    expected = json.loads(manifest.read_text(encoding="utf-8"))
    actual = {rel.as_posix() for rel in sources(path)}
    if not isinstance(expected,dict) or set(expected)!=actual or "src/game_capture_app.py" not in actual:
        raise ValueError("Unexpected release contents")
    for name,digest in expected.items():
        item = path
        for part in Path(name).parts:
            item = item/part
            ordinary(item)
        if not item.is_file() or sha256(item.read_bytes()).hexdigest()!=digest:
            raise ValueError("Changed release file: "+name)
    return len(expected)


def check_release(home,release,ui=False):
    verify(home,release)
    path = home/release
    python = path/".venv/Scripts/python.exe"
    if not python.is_file():
        raise ValueError("Missing release interpreter")
    subprocess.run([str(python),"-m","pip","check"],cwd=path,check=True)
    subprocess.run([str(python),"-m","src.desk.selfcheck",*(["--ui"] if ui else [])],
                   cwd=path,check=True)


def switch(home,release):
    if not re.fullmatch("v[0-9a-f]{32}",release) or not (home/release/"files.json").is_file():
        raise ValueError("Missing release")
    verify(home,release)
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
        check_release(home,release.name)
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
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument("--uninstall",action="store_true")
    modes.add_argument("--versions",action="store_true")
    modes.add_argument("--verify",metavar="VERSION")
    modes.add_argument("--activate",metavar="VERSION")
    args = parser.parse_args()
    if sys.platform!="win32" or sys.version_info<(3,11) or sys.maxsize<2**32:
        parser.error("Requires 64-bit Python 3.11+ on Windows")
    home = Path(os.environ["LOCALAPPDATA"])/"ICTAgentDesktop"
    if args.versions or args.verify or args.activate:
        guarded(home)
        if not home.is_dir():
            parser.error("No managed installation found")
        if args.versions:
            for path in sorted(home.iterdir(),key=lambda p:p.name):
                if re.fullmatch("v[0-9a-f]{32}",path.name):
                    try:
                        print(path.name,verify(home,path.name),"source files verified")
                    except (ValueError,OSError):
                        print(path.name,"invalid or incomplete")
            return
        version = args.verify or args.activate
        check_release(home,version,ui=True)
        if args.activate:
            switch(home,version)
            print("Active version:",version)
        return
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
