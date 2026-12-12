"""Offline desktop action paths. No real desktop, model or external request."""
from copy import deepcopy
from io import BytesIO
import unittest

from PIL import Image

from src.action_review import Denial
from src.desktop_operator import Frame, Halt, PictureReview, requested, run


class FakeWindow:
    name = "Example"
    def __init__(self):
        self.view = {"controls": [dict(role="CheckBox", name="自动换行", state="关闭",
                                       actions=["toggle"], token="private-runtime-id"),
                                  dict(role="Edit", name="", state="", actions=["set_text"], token="edit")],
                     "private": False, "limited": False, "focused": 1}
        self.sent = []
        self.active = True
        self.shots = 0

    def observe(self):
        self.guard()
        return deepcopy(self.view)

    def guard(self):
        if not self.active:
            raise Halt("失焦")

    def resume(self):
        self.guard()

    def capture(self):
        self.shots += 1
        buf = BytesIO()
        Image.new("RGB", (100, 80), "white").save(buf, "PNG")
        return Frame(buf.getvalue(), (-300, 100, -100, 260), (100, 80))

    def perform(self, reply, target, view, frame):
        self.sent.append(reply)
        if reply["action"] == "toggle":
            self.view["controls"][0]["state"] = "开启"


def responses(*items):
    replies = iter(items)
    return lambda *_: next(replies)


TOGGLE = {"action": "toggle", "id": 1}


class OperatorTests(unittest.TestCase):
    def test_preview_and_loop(self):
        window = FakeWindow()
        self.assertTrue(requested("/desktop 找到自动换行"))
        preview = run("开启自动换行", window, responses(TOGGLE), None)
        self.assertEqual(preview.status, "preview")
        self.assertEqual(window.sent, [])
        def ask(payload, frame):
            self.assertNotIn("private-runtime-id", repr(payload))
            if payload["controls"][0]["state"] == "开启":
                return {"action": "done", "answer": "开关已开启"}
            return TOGGLE
        result = run("开启自动换行", window, ask, lambda _: True, mode="guided")
        self.assertEqual(result.status, "done")
        self.assertEqual(window.sent, [TOGGLE])

    def test_refuse_and_replan(self):
        window = FakeWindow()
        def ask(data, frame):
            if not data["events"]:
                return TOGGLE
            self.assertIn("先解释", data["events"][0]["message"])
            return {"action": "ask", "answer": "请核对"}
        out = run("切换", window, ask, lambda _: Denial("先解释"), mode="guided")
        self.assertEqual(out.status, "ask")
        self.assertFalse(window.sent)

    def test_bound_window_stale_control_and_stop(self):
        for change in ("active", "state", "stop"):
            window = FakeWindow()
            stopped = []
            def review(_):
                if change == "active":
                    window.active = False
                elif change == "state":
                    window.view["controls"][0]["state"] = "开启"
                else:
                    stopped.append(True)
                return True
            out = run("调整", window, responses(TOGGLE), review, mode="step", stopped=lambda: bool(stopped))
            self.assertEqual(out.status, "stopped")
            self.assertFalse(window.sent)

    def test_visual_double_consent_and_coordinates(self):
        window = FakeWindow()
        tickets = []
        def review(t):
            self.assertIsInstance(t, PictureReview)
            self.assertNotIn("image", t.for_model())
            tickets.append(t.image)
            return True
        click = dict(action="click", x=50, y=40)
        result = run("点正中", window, responses(dict(action="vision"), click), review, mode="step", vision=True)
        self.assertEqual(result.status, "step")
        self.assertEqual(window.sent, [click])
        self.assertEqual(len(tickets), 2)
        self.assertNotEqual(*tickets)
        self.assertEqual(window.capture().point(50, 40), (-199, 181))
        with self.assertRaises(Halt):
            window.capture().point(100, 40)

    def test_sensitive_or_invalid_action(self):
        window = FakeWindow()
        window.view["private"] = True
        for item in (dict(action="vision"), dict(action="click", x=0, y=0), dict(action="key", key="enter"),
                     dict(action="set_text", id=2, text="x\n"), dict(action="invoke", id=99),
                     dict(action="toggle", id=True), dict(TOGGLE, args="hidden")):
            out = run("检查", window, responses(item), lambda _: True, mode="step", vision=True)
            self.assertEqual(out.status, "stopped")
        self.assertFalse(window.sent)
        self.assertFalse(window.shots)
