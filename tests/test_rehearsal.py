import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import Mock, patch

from src.desk import rehearsal
from src.desk.studio import Studio


class Rehearsal(unittest.TestCase):
    def test_isolated_and_offline(self):
        with TemporaryDirectory() as root, patch("tempfile.tempdir", root), \
                patch("socket.socket.connect", side_effect=AssertionError("network")) as connect, \
                patch("src.assistant.runtime.Endpoint.configured") as model:
            report = rehearsal.run()
            self.assertFalse(report["stopped"])
            self.assertEqual(report["passed"], 7, rehearsal.render(report))
            self.assertEqual(list(Path(root).iterdir()), [])
            self.assertNotIn(root, json.dumps(report))
            self.assertNotIn("演练专用", json.dumps(report, ensure_ascii=False))
            model.assert_not_called()
            connect.assert_not_called()

    def test_failure_and_stop(self):
        with patch("src.desk.rehearsal.build", side_effect=OSError("private filename")):
            result = rehearsal.run(Mock(side_effect=[False, True]))
        self.assertTrue(result["stopped"])
        self.assertEqual(result["passed"], 0)
        self.assertEqual(len(result["cases"]), 1)
        self.assertNotIn("private", rehearsal.render(result))
        self.assertIn("已停止", rehearsal.render(result))

    def test_studio_requires_confirmation(self):
        ui = Mock()
        with patch("src.desk.studio.confirm", side_effect=[False,True]):
            Studio.rehearse(ui)
            ui.run.assert_not_called()
            Studio.rehearse(ui)
            work, show = ui.run.call_args.args
            ui.stop.is_set.return_value = False
            show(work())
            self.assertIn("7/7", ui.show.call_args.args[0])
