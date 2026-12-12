"""Smoke paths on synthetic storage only. No calls to the OS recycle bin or a real model."""
from dataclasses import replace
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import time
from unittest import TestCase

from src.action_review import Denial
from src.disk_panel import SpaceStore, scan, overview, protect_memory, advise
from src.disk_space import DAY, disk_request
from src.memory_workflow import Memory, MemoryStore


class SpacePaths(TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.base = Path(tmp.name)
        self.root = self.base / "disk"
        self.store = SpaceStore(self.base / "space.db")
        self.now = time.time()

    def put(self, name, body=b"data"):
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(body)
        os.utime(path, (self.now-40*DAY,)*2)
        return path

    def test_scope_memory_and_history(self):
        self.assertTrue(disk_request("C盘快满了"))
        self.put("Temp/valuable.tmp")
        self.put("Windows/Temp/update.tmp")
        self.put("Saved Games/Temp/a.tmp")
        original = self.put("Temp/linked.tmp")
        os.link(original, self.root / "other.tmp")
        self.put("AppData/Local/D3DSCache/a.bin")
        mem = self.base / "memory.db"
        MemoryStore(mem, lambda _: [1], embedding_model="fixture").save(Memory("1", "资料", "valuable.tmp 有用"))
        report = scan(self.root)
        self.assertEqual(report.logical, 20)
        self.assertEqual(protect_memory(report, mem), 1)
        self.assertEqual([i.kind for i in report.candidates], ["cache"])
        for n in range(3):
            # Simulated daily samples, independent of free space on the host.
            sample = replace(report, at=self.now+n*DAY, free=1000-100*n)
            self.store.record(sample)
        self.assertEqual(sample.trend["days_left"], 8)
        self.assertIn("空间变化", overview(sample))

    def test_duplicate_advice_denial_and_explicit_restore(self):
        keep = self.put("Downloads/file.zip")
        self.put("Downloads/file2.zip")
        report = scan(self.root, duplicates=True)
        self.assertEqual(len(report.candidates), 1)
        requests = []

        def decide(payload):
            requests.append(payload)
            return dict(answer="复核", suggest=[0] if len(requests) == 1 else [])

        self.assertEqual(advise(report, "怎么清理", decide, lambda _: Denial("保留下载包"))[1], [])
        self.assertIn("保留下载包", str(requests[-1]["events"]))
        self.assertNotIn("file.zip", str(requests))
        row = self.store.stage(report, report.candidates[0])
        keep.write_bytes(b"user edit")
        with self.assertRaises(ValueError):
            self.store.finish(report, [row], purge=True)
        reopened = SpaceStore(self.base / "space.db")
        self.assertEqual(reopened.finish(report, reopened.held(report))[0], 1)
        self.assertEqual((self.root / row.item.relative).read_bytes(), b"data")

    def test_confirmed_temporary_file_only(self):
        original = self.put("Temp/example.tmp")
        untouched = self.put("Temp/homework.pdf")
        report = scan(self.root)
        row = self.store.stage(report, report.candidates[0])
        self.assertFalse(original.exists())
        self.assertTrue((self.root / row.held().relative).exists())
        self.assertEqual(self.store.finish(report, [row], purge=True)[0], 1)
        self.assertFalse(self.store.held(report))
        self.assertTrue(untouched.exists())

    def test_cross_volume_when_available(self):
        if not Path("/dev/shm").is_dir() or self.base.stat().st_dev == Path("/dev/shm").stat().st_dev:
            self.skipTest("需要另一临时卷")
        original = self.put("Videos/show.mp4", b"transfer")
        report = scan(self.root)
        with TemporaryDirectory(dir="/dev/shm") as destination:
            row = self.store.stage(report, report.largest[0], destination=destination)
            self.assertEqual(Path(row.backup).read_bytes(), b"transfer")
            self.store.finish(report, [row])
            self.assertEqual(original.read_bytes(), b"transfer")
