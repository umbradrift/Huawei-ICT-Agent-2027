from hashlib import sha256
import json
from unittest import TestCase
from unittest.mock import patch
from scripts.check_holdout import DEMO,HELD_OUT,evaluate,unpack
from src.assistant.tasks import step


class Holdout(TestCase):
    def test_public_replay(self):
        result = evaluate(DEMO)
        self.assertEqual(result["delivered"],len(DEMO),result)

    def test_pack_boundary(self):
        def read(items):
            raw = json.dumps(items).encode()
            return unpack(raw,sha256(raw).hexdigest())
        row = dict(goal="测试占位，不是评测样本",family="doc_terms")
        self.assertEqual(read([row]),{row["goal"]:row["family"]})
        for data in [[row,row],[dict(row,goal=next(iter(DEMO)))],[dict(row,family="page_text")],
                     [dict(row,goal="请帮忙处理一下：给这些附件生成校验清单。")]]:
            with self.assertRaises(ValueError):
                read(data)
        with self.assertRaises(ValueError):
            unpack(b"[]","wrong")

    def test_only_exact_plans_run(self):
        with patch("scripts.check_holdout.check_files") as run:
            for wrong in [[step("hardware")],[step("page_text"),step("manifest")],[]]:
                report = evaluate(DEMO,lambda _:wrong)
                self.assertEqual(report["needs_review"],len(DEMO))
            run.assert_not_called()

    def test_grader_only(self):
        for key in HELD_OUT:
            # Synthetic stub tests the grader without giving the local planner any holdout wording.
            result = evaluate({"fixture":key},lambda _: [step(key),step("manifest",source=1)])
            self.assertEqual(result["delivered"],1,key)
