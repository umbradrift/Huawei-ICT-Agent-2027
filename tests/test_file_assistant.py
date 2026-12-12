"""Focused paths for document evidence, reversible drafts and ZIP handoff."""
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch
from zipfile import ZipFile

from src import file_changes
from src.file_task_panel import DesktopFileAgent, FolderDraft, desktop_file_task
from src.file_archives import ArchivePlan


class FileAssistantTests(TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name) / "文件"
        self.root.mkdir()
        self.db = self.root.parent / "draft.sqlite3"

    def write(self, name, text):
        (self.root / name).write_text(text, encoding="utf8")

    def test_content_evidence_to_agent_and_local_diff(self):
        self.write("初稿.txt", "研究方法\n实验组平均值 82")
        self.write("副本.txt", "研究方法\n实验组平均值 82")
        with ZipFile(self.root / "版本二.docx", "w") as z:
            z.writestr("word/document.xml",
                       "<w:p><w:t>研究方法\n实验组平均值 82\n新增实验数据及内部编号 XYZ</w:t></w:p>")
        agent = DesktopFileAgent({"selected": self.root}, content=True,
                                 embed=lambda s: [1, 0] if "新增" in s or "补充" in s else [0, 1])

        def decide(ctx):
            log = ctx["history"]
            self.assertNotIn("XYZ", str(log))
            if not log:
                return dict(tool="search_content", arguments=dict(root_id="selected", query="补充", semantic=True))
            left = log[0]["result"]["files"][0]
            self.assertEqual(left["name"], "版本二.docx")
            if len(log) == 1:
                return dict(tool="find_duplicates", arguments=dict(root_id="selected"))
            group = log[1]["result"]["groups"][0]
            self.assertEqual(group["copies"], 2)
            if len(log) == 2:
                return dict(tool="compare_files", arguments=dict(left=left["id"], right=group["files"][0]["id"],
                                                                clues=["实验数据"]))
            self.assertEqual(log[-1]["result"]["files"][0]["matched_clues"], ["实验数据"])
            return {"answer": left["name"]}

        self.assertEqual(desktop_file_task("补了数据的版本", agent, decide), "版本二.docx")
        self.assertIn("XYZ", str(agent.insights.local))
        with self.assertRaises(ValueError):
            DesktopFileAgent({"selected": self.root}).call("search_content", {"root_id": "selected"})

    def test_organization_and_reopen_for_rollback(self):
        self.write("录屏.mp4", "media")
        self.write("录屏.srt", "subtitles")
        self.write("启动.cmd", "skip")
        draft = FolderDraft.capture(self.root, self.db)
        agent = DesktopFileAgent({"selected": self.root}, folder_draft=draft)
        steps = iter([dict(tool="stage_organize", arguments={}), dict(answer="等待确认")])
        desktop_file_task("整理下载", agent, lambda _: next(steps))
        rev = draft.preview()["revision"]
        self.assertFalse((self.root / "视频").exists())
        self.assertEqual(len(draft.apply(rev)["completed"]), 2)
        self.assertTrue((self.root / "视频/录屏.srt").exists())
        self.assertTrue((self.root / "启动.cmd").exists())
        self.write("录屏.srt", "用户新文件")
        with self.assertRaises(FileExistsError):
            FolderDraft(self.db).rollback(rev)
        (self.root / "录屏.srt").unlink()
        self.assertEqual(len(FolderDraft(self.db).rollback(rev)["completed"]), 2)
        self.assertTrue((self.root / "录屏.mp4").exists())
        self.assertFalse((self.root / "视频").exists())

    def test_partial_apply_only_reverses_finished_steps(self):
        self.write("a.txt", "a")
        self.write("b.txt", "b")
        draft = FolderDraft.capture(self.root, self.db)
        plan = draft.stage_moves(draft.organize())
        original = file_changes.move

        def interrupt(root, source, target, identity):
            if source == "b.txt":
                raise PermissionError("文件占用")
            original(root, source, target, identity)

        with patch.object(file_changes, "move", interrupt):
            self.assertTrue(draft.apply(plan["revision"])["failure"])
        self.assertEqual(len(FolderDraft(self.db).rollback(plan["revision"])["completed"]), 1)
        self.assertTrue((self.root / "b.txt").exists())

    def test_zip_preview_and_restore_to_fresh_destination(self):
        self.write("报告.txt", "完成")
        agent = DesktopFileAgent({"selected": self.root}, content=True)
        cid = agent.search_files("selected", suffix=".txt")["files"][0]["id"]
        steps = iter([dict(tool="plan_zip", arguments=dict(ids=[cid], name="资料.zip")), dict(answer="待确认")])
        desktop_file_task("打包", agent, lambda _: next(steps))
        self.assertFalse((self.root / "资料.zip").exists())
        agent.archive_plan.publish()
        zipped = agent.search_files("selected", suffix=".zip")["files"][0]["id"]
        proposal = ArchivePlan(agent, "plan_unzip", dict(candidate_id=zipped, name="解包"))
        proposal.publish()
        self.assertEqual((self.root / "解包/报告.txt").read_text(encoding="utf8"), "完成")
