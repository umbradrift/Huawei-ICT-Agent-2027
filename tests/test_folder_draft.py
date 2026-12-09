from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from src.file_agent import FileAgent, run_file_task
from src.folder_draft import FolderDraft


class FolderDraftTest(unittest.TestCase):
    def setUp(self):
        temporary = TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        base = Path(temporary.name)
        self.root = base / "files"
        (self.root / "归档").mkdir(parents=True)
        self.source = self.root / "报告.pdf"
        self.source.write_bytes(b"report")
        self.draft = FolderDraft.capture(self.root, base / "draft.sqlite")

    def stage(self):
        return self.draft.call("stage_file_moves", {"moves": [
            {"source": "报告.pdf", "target": "归档/已交.pdf"},
            {"source": "归档/已交.pdf", "target": "归档/最终.pdf"},
        ]})

    def test_persistent_preview_undo_redo_and_apply(self):
        preview = self.stage()
        self.assertTrue(self.source.exists())
        self.assertEqual(preview["entries"][-1]["path"], "归档/最终.pdf")
        reopened = FolderDraft(self.draft.database)
        reopened.step(-1)
        self.assertTrue(reopened.preview()["can_redo"])
        with self.assertRaises(ValueError):
            reopened.apply(preview["revision"])
        reopened.step(1)
        with self.assertRaises(ValueError):
            reopened.call("apply", {})
        self.assertEqual(len(reopened.apply(preview["revision"])["completed"]), 2)
        self.assertEqual((self.root / "归档/最终.pdf").read_bytes(), b"report")
        self.assertFalse(self.source.exists())

    def test_file_agent_can_stage_but_has_no_apply_tool(self):
        agent = FileAgent({"files": self.root}, folder_draft=self.draft)

        def decide(request, tools, history):
            self.assertIn("stage_file_moves", tools)
            self.assertNotIn("apply", tools)
            if not history:
                return {"tool": "stage_file_moves", "arguments": {"moves": [
                    {"source": "报告.pdf", "target": "归档/已交.pdf"},
                ]}}
            self.assertEqual(history[-1]["result"]["cursor"], 1)
            return {"answer": "草稿已准备。"}

        self.assertEqual(run_file_task("移动报告", agent, decide), "草稿已准备。")
        self.assertTrue(self.source.exists())

    def test_batch_rule_filters_and_renames_without_touching_files(self):
        result = self.draft.call("stage_folder_rule", {
            "suffix": ".PDF", "destination": "归档", "prefix": "已交-",
            "replace": ["报告", "实验"],
        })
        self.assertEqual(result["steps"], [[["报告.pdf", "归档/已交-实验.pdf"]]])
        self.assertTrue(self.source.exists())

    def test_conflict_blocks_batch_before_first_move(self):
        preview = self.stage()
        (self.root / "归档/最终.pdf").write_text("unrelated")
        with self.assertRaises(FileExistsError):
            self.draft.apply(preview["revision"])
        self.assertTrue(self.source.exists())

    def test_rejects_escape_and_stale_source(self):
        with self.assertRaises(ValueError):
            self.draft.stage_moves([{"source": "报告.pdf", "target": "../elsewhere.pdf"}])
        preview = self.stage()
        self.source.write_bytes(b"new report")
        with self.assertRaises(ValueError):
            self.draft.apply(preview["revision"])
        self.assertEqual(self.source.read_bytes(), b"new report")
