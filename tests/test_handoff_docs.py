from unittest import TestCase
from unittest.mock import patch
from scripts.check_handoff import check
from src.assistant.builtin import build


class HandoffDocs(TestCase):
    def test_catalog_and_isolated_archive(self):
        with patch("socket.socket.connect",side_effect=AssertionError("offline")):
            report = check()
        self.assertEqual(report["tools"],len(build().tools))
        self.assertEqual(report["contracts"],[1,2])
        self.assertEqual(len(report["sha256"]),64)
