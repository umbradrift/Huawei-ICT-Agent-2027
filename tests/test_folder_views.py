from pathlib import Path
import unittest

from src.folder_views import FolderViews, child_index, draft_paths, fit_rectangle, tree_layout


class FolderViewTest(unittest.TestCase):
    def test_tree_keeps_empty_directories_and_places_siblings_apart(self):
        children = child_index([
            {"path": "课件", "kind": "directory"},
            {"path": "课件/实验.pdf", "kind": "file"},
            {"path": "待处理", "kind": "directory"},
        ])
        self.assertEqual(children["待处理"], [])
        coords = tree_layout(children)
        self.assertEqual(set(coords), {"", "课件", "课件/实验.pdf", "待处理"})
        self.assertGreater(coords["课件/实验.pdf"][0], coords["课件"][0])
        self.assertNotEqual(coords["课件/实验.pdf"][1], coords["待处理"][1])

    def test_absolute_hover_reports_preview_and_original_after_two_moves(self):
        root = Path.cwd()
        desired, original = draft_paths(root, "归档/定稿.pdf", [
            [["报告.pdf", "草稿.pdf"]],
            [["草稿.pdf", "归档/定稿.pdf"]],
        ])
        self.assertEqual(Path(desired), root / "归档" / "定稿.pdf")
        self.assertEqual(Path(original), root / "报告.pdf")
        self.assertTrue(Path(original).is_absolute())

    def test_primary_monitor_ratio_is_fitted_and_shortcuts_are_recognized(self):
        self.assertEqual(fit_rectangle(800, 600, 16 / 9), (800, 450))
        self.assertEqual(fit_rectangle(800, 600, 9 / 16), (337, 600))
        self.assertEqual(FolderViews.kind("项目.LNK", "file"), "快捷方式")
        self.assertEqual(FolderViews.kind("主页.url", "file"), "快捷方式")
