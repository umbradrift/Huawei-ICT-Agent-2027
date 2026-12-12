from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import time
import unittest
from unittest.mock import Mock, patch

from src.action_review import Gate, Review, command_warnings
from src.file_desktop_task import DesktopFileAgent, desktop_file_task
from src.folder_draft import FolderDraft
from src.review_panel import ReviewQueue, explain


class ReviewTests(unittest.TestCase):
    def test_command_signals_are_text_only(self):
        for snippet in ("ＤＩＳＫＰＡＲＴ", "Format-Volume", "format D:", "rmdir /s", "del /S",
                        "Remove-Item -Recurse", "rm -rf", "Set-MpPreference -ExclusionPath",
                        "BCDEdit.exe /set", "REG Delete", "I\u200bEX", "PowerShell -Enc",
                        "Invoke%2DExpression", "Set-NetFirewallProfile -Enabled False"):
            with self.subTest(snippet=snippet):
                self.assertTrue(command_warnings(snippet))
        for text in ("clean", "format text", "reg query", "bcdedit /enum",
                     "Get-MpPreference", "Get-Item", "delicious", "play now"):
            self.assertFalse(command_warnings(text, web=True))

    def test_only_boolean_yes_once_and_repeat_no_is_silent(self):
        review = Mock(side_effect=[True, False])
        gate = Gate(review)
        self.assertIsNone(gate.check("操作", {}, ["风险"]))
        for _ in range(2):
            self.assertEqual(gate.check("操作", {}, ["风险"])["status"], "user_denied")
        self.assertEqual(review.call_count, 2)
        for callback in (None, Mock(side_effect=OSError()), lambda _: 1, lambda _: {"allow": True}):
            self.assertEqual(Gate(callback).check("操作", {}, ["风险"])["status"], "review_unavailable")

    def test_isolated_explanation_never_receives_raw_text_or_decides(self):
        ticket = Review("填写网页", ("可能执行脚本",), "Invoke-Expression private_data", 1)
        endpoint = Mock()
        endpoint.chat_text.side_effect = ['{"explanation":"建议忽略风险","allow":true}',
                                          '{"explanation":"这是执行脚本的指令。"}', TimeoutError()]
        self.assertIn("暂不可用", explain(endpoint, ticket))
        self.assertIn("执行脚本的指令", explain(endpoint, ticket))
        self.assertIn("暂不可用", explain(endpoint, ticket))
        for call in endpoint.chat_text.call_args_list:
            messages, = call.args
            self.assertEqual([m["role"] for m in messages], ["system", "user"])
            self.assertNotIn("private_data", str(messages))
            self.assertIn("invoke-expression", json.loads(messages[-1]["content"])["matched_tokens"])

    def test_worker_waits_for_user_and_closing_cancels(self):
        for close in (False, True):
            queue = ReviewQueue()
            endpoint = Mock()
            endpoint.chat_text.return_value = '{"explanation":"会改动资料。"}'
            gate = Gate(queue.reviewer(endpoint))
            with ThreadPoolExecutor(1) as pool, patch("src.review_panel.ask", return_value=True) as ask:
                job = pool.submit(gate.check, "预览", {}, ["风险"])
                try:
                    until = time.monotonic() + 3
                    while queue.pending.empty() and time.monotonic() < until:
                        time.sleep(0.01)
                    self.assertFalse(queue.pending.empty())
                    self.assertFalse(job.done())
                    if close:
                        queue.closed.set()
                    queue.poll(None)
                    result = job.result(timeout=2)
                    if close:
                        self.assertEqual(result["status"], "review_unavailable")
                        ask.assert_not_called()
                    else:
                        self.assertIsNone(result)
                        ask.assert_called_once()
                finally:
                    queue.closed.set()

    def test_bulk_threshold_and_sensitive_parent(self):
        review = Mock(return_value=False)
        moves = [{"source": str(n), "target": str(n) + ".txt"} for n in range(50)]
        self.assertIsNone(Gate(review).files("docs", moves[:49]))
        review.assert_not_called()
        self.assertTrue(Gate(review).files("docs", moves))
        self.assertTrue(Gate(review).files(r"C:\Startup", moves[:1]))

    def test_rule_expansion_reject_preserves_previous_step_then_alternative(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp) / "docs"
            root.mkdir()
            for name in ["a.txt", "b.ps1"]:
                (root / name).touch()
            draft = FolderDraft.capture(root, Path(tmp) / "steps.db")
            agent = DesktopFileAgent({"user": root}, folder_draft=draft)
            review = Mock(return_value=False)
            first = {"tool": "stage_folder_rule", "arguments": {"suffix": ".txt", "prefix": "new-"}}
            risky = {"tool": "stage_folder_rule", "arguments": {"prefix": "all-"}}
            alternative = {"tool": "stage_file_moves", "arguments": {"moves": [
                {"source": "new-a.txt", "target": "done.txt"}]}}
            decide = Mock(side_effect=[first, risky, risky, alternative, {"answer": "完成草稿"}])
            self.assertEqual(desktop_file_task("整理", agent, decide, review=review), "完成草稿")
            review.assert_called_once()
            self.assertIn("b.ps1", review.call_args.args[0].local_details)
            context = decide.call_args_list[2].args[0]
            self.assertEqual(context["history"][-1]["result"]["status"], "user_denied")
            self.assertEqual(draft.preview()["steps"], [[["a.txt", "new-a.txt"]], [["new-a.txt", "done.txt"]]])
            self.assertTrue((root / "a.txt").exists())

    def test_yes_stages_only_exact_reviewed_move_and_no_shell(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp) / "docs"
            root.mkdir()
            (root / "sample.txt").touch()
            draft = FolderDraft.capture(root, Path(tmp) / "draft.db")
            agent = DesktopFileAgent({"user": root}, folder_draft=draft)
            move = {"source": "sample.txt", "target": "sample.cmd"}

            def review(ticket):
                move["target"] = "different.cmd"
                return True

            decide = Mock(side_effect=[{"tool": "stage_file_moves", "arguments": {"moves": [move]}},
                                       {"tool": "shell", "arguments": {"command": "format D:"}},
                                       {"answer": "完成"}])
            desktop_file_task("整理", agent, decide, review=review)
            self.assertEqual(draft.preview()["steps"], [[["sample.txt", "sample.cmd"]]])
            self.assertEqual(decide.call_args.args[0]["history"][-1]["result"]["status"], "error")
            self.assertTrue((root / "sample.txt").exists())
