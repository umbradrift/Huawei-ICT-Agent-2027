from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from src.file_agent import FileAgent, run_file_task


class FileAgentTest(unittest.TestCase):
    def test_search_ranks_exact_filename_and_dispatches_only_verified_id(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "报告-final.PDF").write_text("submitted")
            (root / "副本-报告-final.pdf").write_text("draft")
            calls = []
            agent = FileAgent({"course": root}, lambda action, path: calls.append((action, path)))

            def decide(request, tools, history):
                if not history:
                    return {"tool": "search_files", "arguments": {
                        "root_id": "course", "name": request}}
                if len(history) == 1:
                    found = history[0]["result"]["files"][0]
                    self.assertEqual(found["name"], "报告-final.PDF")
                    return {"tool": "reveal_file", "arguments": {"candidate_id": found["id"]}}
                self.assertEqual(history[-1]["result"]["status"], "dispatched")
                return {"answer": "已请求资源管理器定位报告。"}

            self.assertIn("定位", run_file_task("报告-final.pdf", agent, decide))
            self.assertEqual(calls, [("reveal_file", root / "报告-final.PDF")])

    def test_candidate_rejects_changes_and_executable_open(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            doc = root / "file.pdf"
            doc.write_text("original")
            (root / "setup.exe").touch()
            agent = FileAgent({"course": root}, lambda *_: self.fail("Unexpected desktop action"))
            doc_id = agent.search_files("course", "file.pdf")["files"][0]["id"]
            exe_id = agent.search_files("course", "setup.exe")["files"][0]["id"]
            doc.write_text("edited")
            with self.assertRaises(ValueError):
                agent.reveal_file(doc_id)
            with self.assertRaises(ValueError):
                agent.open_document(exe_id)
            with self.assertRaises(KeyError):
                agent.get_file_details("unknown")

    @unittest.skipUnless(__import__("os").name != "nt", "Symlink creation differs on Windows")
    def test_search_does_not_follow_linked_directories(self):
        with TemporaryDirectory() as tmp:
            base = Path(tmp)
            root, outside = base / "root", base / "outside"
            root.mkdir()
            outside.mkdir()
            (outside / "private.pdf").touch()
            (root / "linked").symlink_to(outside, target_is_directory=True)
            agent = FileAgent({"root": root})
            result = agent.search_files("root", "private")
            self.assertEqual(result["files"], [])
            self.assertTrue(result["partial"])
