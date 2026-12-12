"""New desktop learning paths only. UIA, models and the installed app are simulated."""
from copy import deepcopy
from dataclasses import replace
from pathlib import Path
import tempfile
import unittest

from src.action_review import Denial
from src.desktop_experience import App, Experience, candidates, forget, history
from src.desktop_operator import run
from src.memory_selection import Memory
from src.memory_workflow import MemoryStore


APP = App("Example.exe", "path-digest", "1.2.3.4")
TASK = "打开显示选项并开启自动换行"
DONE = dict(action="done", answer="已看到开启状态")


class Window:
    name = "示例窗口"

    def __init__(self, reverse=False):
        self.reverse = reverse
        self.count = 0
        self.drift = False

    def guard(self):
        pass

    resume = guard

    def observe(self):
        name = "自动换行" if not self.drift or not self.count else "新版换行"
        controls = [dict(name="显示选项", role="TreeItem", actions=["collapse" if self.count else "expand"],
                         state="已展开" if self.count else "已收起", token=f"runtime-{self.reverse}", feature="a"),
                    dict(name="帮助", role="Button", actions=["invoke"], state="", token="runtime-other")]
        if self.count:
            controls.append(dict(name=name, role="CheckBox", actions=["toggle"],
                                 state="开启" if self.count == 2 else "关闭", token="runtime-check"))
        if self.reverse:
            controls.reverse()
        return dict(controls=controls, focused=0, limited=False, private=False)

    def perform(self, reply, target, view, frame):
        self.count += 1


class Learning(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name) / "memory.sqlite3"
        self.calls = []
        def embed(text):
            self.calls.append(text)
            return [0, 1] if "其他" in text else [1, 0]
        self.store = MemoryStore(self.path, embed, embedding_model="fake")

    def learn(self):
        trail = Experience(APP)
        replies = iter([dict(action="expand", id=1), dict(action="toggle", id=3), DONE])
        result = run(TASK, Window(), lambda *_: next(replies), lambda _: True, mode="guided", experience=trail)
        self.assertEqual(result.status, "done")
        self.assertFalse(history(self.path, APP))
        lesson = trail.lesson(TASK, "只调整编辑器显示")
        memory = lesson.memory()
        self.store.save(memory, attach=lesson.attach)
        self.assertEqual(self.calls, [memory.detail, memory.title])
        self.assertNotIn("runtime-", memory.detail)
        return memory

    def test_exact_reopen_and_remap_requires_approval(self):
        memory = self.learn()
        def offline(_):
            self.fail("exact lookup should not embed again")
        store = MemoryStore(self.path, offline, embedding_model="fake")
        window = Window(reverse=True)
        hints, reviews = [], []
        def model(data, frame):
            hint = data.get("experience_hint")
            if not hint:
                return DONE
            hints.append(hint["id"])
            return dict(action=hint["action"], id=hint["id"])
        result = run(TASK, window, model, lambda t: reviews.append(t) or True, mode="guided",
                     experience=Experience(APP, store))
        self.assertEqual((result.status, hints, len(reviews)), ("done", [2, 1], 2))
        self.assertEqual(history(self.path, APP)[0][0], memory.id)

    def test_semantic_title_then_hint_and_denial(self):
        self.learn()
        self.store.save(Memory("other", "无关隐私标题", "无关隐私内容"))
        seen = []
        def model(data, frame):
            seen.append(deepcopy(data))
            if len(seen) == 1:
                return dict(action="use_experience", id=1)
            if len(seen) == 2:
                return dict(action="expand", id=1)
            return dict(action="ask", answer="等待补充")
        window = Window()
        result = run("让长行折到下一行", window, model, lambda _: Denial("先等等"), mode="guided",
                     experience=Experience(APP, self.store))
        self.assertEqual(result.status, "ask")
        self.assertIn("experience_titles", seen[0])
        self.assertNotIn("只调整编辑器显示", repr(seen[0]))
        self.assertNotIn("无关隐私", repr(seen))
        self.assertNotIn("experience_titles", seen[1])
        self.assertEqual(seen[1]["experience_hint"]["note"], "只调整编辑器显示")
        self.assertNotIn("experience_hint", seen[2])
        self.assertIn("先等等", seen[2]["events"][0]["message"])
        self.assertEqual(window.count, 0)

    def test_drift_and_scope(self):
        self.learn()
        window = Window()
        window.drift = True
        self.assertFalse(candidates(self.store, replace(APP, version="2"), TASK, window.observe()))
        self.assertFalse(candidates(self.store, replace(APP, scope="another"), TASK, window.observe()))
        self.assertFalse(candidates(self.store, APP, "其他任务", window.observe()))
        seen = []
        def model(data, frame):
            seen.append("experience_hint" in data)
            return dict(action="expand", id=1) if len(seen) == 1 else dict(action="ask", answer="界面变了")
        result = run(TASK, window, model, lambda _: True, mode="guided", experience=Experience(APP, self.store))
        self.assertEqual(seen, [True, False])
        self.assertEqual(result.status, "ask")

    def test_no_sensitive_or_unverified_learning(self):
        for op in ("click", "set_text", "key", "invoke"):
            trail = Experience(APP)
            view = Window().observe()
            trail.observe(op, view["controls"][0], view, view, lambda _: None)
            trail.finished = True
            with self.assertRaises(ValueError):
                trail.lesson(TASK, "")
        trail = Experience(APP)
        run(TASK, Window(), lambda *_: dict(action="expand", id=1), None, mode="preview", experience=trail)
        with self.assertRaises(ValueError):
            trail.lesson(TASK, "")

    def test_atomic_write_and_forget(self):
        memory = self.learn()
        def broken(db, key):
            raise ValueError("interrupted")
        with self.assertRaises(ValueError):
            self.store.save(Memory("broken", "失败", "未写完"), attach=broken)
        with self.assertRaises(ValueError):
            forget(self.path, replace(APP, scope="unrelated"), memory.id)
        self.assertEqual(len(self.store.rank(TASK)), 1)
        forget(self.path, APP, memory.id)
        self.assertEqual(history(self.path, APP), [])
        self.assertFalse(self.store.rank(TASK))
