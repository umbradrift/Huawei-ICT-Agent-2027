"""Opt-in CDN smoke test in disposable placeholder directories. No downloaded code is run."""
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from src.mods.batch import Batch
from src.mods.sources import request


def check(game, marker, goals, count):
    calls = []

    def fetch(url, limit):
        calls.append(url)
        return request(url, limit)

    with TemporaryDirectory() as temp:
        base = Path(temp)
        root = base / game
        root.mkdir()
        placeholder = root / marker
        placeholder.touch()
        batch = Batch(root, base / "storage", fetch=fetch)
        plan = batch.install_mods(packages=goals, online=True)
        if len(calls) != count or len(plan["after"]) != count:
            raise RuntimeError("Unexpected dependency graph")
        applied = batch.apply(plan["revision"])
        if not applied or batch.check()["changed"]:
            raise RuntimeError("Deployment mismatch")
        batch.apply(batch.engine.undo()["revision"])
        if [f for f in root.rglob("*") if f.is_file()] != [placeholder]:
            raise RuntimeError("Rollback mismatch")
        batch.install_mods(packages=goals, online=True)
        if len(calls) != count:
            raise RuntimeError("Cache miss")
        print(game, count, "packages,", applied, "files, rollback and cache OK")


if __name__ == "__main__":
    check("lethal-company", "Lethal Company.exe", ["notnotnotswipez-MoreCompany-1.8.1",
                                                 "Sligili-More_Emotes-1.3.3"], 4)
    check("valheim", "valheim.exe", ["denikson-BepInExPack_Valheim-5.4.2202"], 1)
