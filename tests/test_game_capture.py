from dataclasses import replace
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest

from PIL import Image

from src.game_capture import CaptureError, CaptureLibrary, CaptureSession, Display, GameWindow, WindowState
from src.windows_game_capture import _display_index


def image_bytes(color, format="PNG"):
    data = BytesIO()
    Image.new("RGB", (8, 6), color).save(data, format)
    return data.getvalue()


class CaptureTests(unittest.TestCase):
    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.path = Path(directory.name) / "captures.db"
        self.library = CaptureLibrary(self.path)
        self.native_image = image_bytes("red")
        self.window = GameWindow(123, 456, 100.0, "game.exe")
        self.monitor = Display(789, r"\\.\DISPLAY2", (-1920, 0, 0, 1080))
        self.state = WindowState(self.monitor, True)
        self.calls = []
        self.window_image = self.native_image
        self.now = 7
        self.change_during_display = False
        self.session = CaptureSession(self.library, lambda _: self.state, self.grab, lambda: self.now)

    def grab(self, source, window, monitor):
        self.calls.append((source, window, monitor))
        if source == "window":
            if self.window_image is None:
                raise CaptureError("窗口没有新帧。", fallback_allowed=True)
            return self.window_image
        if self.change_during_display:
            self.state = replace(self.state, foreground=False)
        return self.native_image

    def test_window_is_preferred_and_library_is_scoped_and_persistent(self):
        result = self.session.capture_window("game", self.window)
        self.assertEqual(self.calls, [("window", self.window, None)])
        self.assertEqual(result.status, "saved")
        stored = CaptureLibrary(self.path).get("game", result.capture_id)
        self.assertEqual((stored["source"], stored["image"], stored["width"], stored["height"]),
                         ("window", self.native_image, 8, 6))
        self.assertIsNone(self.library.get("another-game", result.capture_id))

    def offer(self):
        self.window_image = None
        return self.session.capture_window("game", self.window).offer

    def test_offer_by_itself_cannot_grab_monitor_and_approval_is_one_use(self):
        offer = self.offer()
        self.assertIsNotNone(offer)
        self.assertEqual(self.session.capture_display(offer).status, "unavailable")
        self.assertEqual(len(self.calls), 1)
        approval = self.session.approve_display(offer)
        result = self.session.capture_display(approval)
        self.assertEqual(self.calls[-1], ("display", self.window, self.monitor))
        self.assertEqual(result.status, "saved")
        stored = self.library.get("game", result.capture_id)
        self.assertEqual((stored["source"], stored["display_name"]), ("display", self.monitor.name))
        self.assertEqual(self.session.capture_display(approval).status, "unavailable")
        self.assertEqual(len(self.calls), 2)

    def test_rejection_and_expiration_block_capture(self):
        offer = self.offer()
        self.session.cancel_fallback()
        self.assertIsNone(self.session.approve_display(offer))
        approval = self.session.approve_display(self.offer())
        self.now += 30
        self.assertEqual(self.session.capture_display(approval).status, "unavailable")
        self.assertTrue(all(source == "window" for source, _, _ in self.calls))
        self.assertFalse(self.library.recent("game"))

    def test_switching_window_or_display_blocks_approved_capture(self):
        for changed in [None, replace(self.state, foreground=False),
                        WindowState(replace(self.monitor, handle=654), True)]:
            with self.subTest(state=changed):
                self.state = WindowState(self.monitor, True)
                approval = self.session.approve_display(self.offer())
                self.state = changed
                self.assertEqual(self.session.capture_display(approval).status, "unavailable")
        self.assertTrue(all(source == "window" for source, _, _ in self.calls))

    def test_focus_change_while_grabbing_discards_pixels(self):
        approval = self.session.approve_display(self.offer())
        self.change_during_display = True
        self.assertEqual(self.session.capture_display(approval).status, "unavailable")
        self.assertFalse(self.library.recent("game"))

    def test_window_black_frame_can_offer_fallback_but_restricted_target_cannot(self):
        self.window_image = image_bytes("black")
        result = self.session.capture_window("game", self.window)
        self.assertEqual(result.status, "consent_required")
        self.assertFalse(self.library.recent("game"))
        self.state = replace(self.state, capture_allowed=False)
        self.assertEqual(self.session.capture_window("game", self.window).status, "unavailable")
        self.assertEqual(len(self.calls), 1)

    def test_import_preserves_bytes_and_records_no_window(self):
        image = image_bytes("blue", "JPEG")
        capture = self.library.save("game", "import", image)
        row = self.library.get("game", capture)
        self.assertEqual((row["encoding"], row["image"]), ("JPEG", image))
        self.assertIsNone(row["window_handle"])

    def test_dxgi_maps_by_monitor_and_name_even_with_multiple_adapters(self):
        output = SimpleNamespace(attached_to_desktop=True, hmonitor=self.monitor.handle,
                                 devicename=self.monitor.name)
        other = SimpleNamespace(attached_to_desktop=True, hmonitor=42, devicename=self.monitor.name)
        self.assertEqual(_display_index([[other], [other, output]], self.monitor), (1, 1))
        for outputs in [[], [[output], [output]]]:
            with self.assertRaises(CaptureError):
                _display_index(outputs, self.monitor)
