import unittest

from src.memory_selection import Memory, answer_with_memory


class MemorySelectionTest(unittest.TestCase):
    def setUp(self):
        self.prefix = [{"role": "user", "content": "最后交了哪一版？"}]
        self.memories = [
            Memory("old", "数电实验三互评新版，待提交", "未提交"),
            Memory("sent", "数电实验三已提交，平台回执", "已提交第二版，回执 K7RX"),
        ]

    def test_selected_memory_is_only_context_added_to_answer(self):
        requests, queries = [], []
        steps = iter([
            {"action": "next_page"},
            {"action": "expand", "memory_id": "sent"},
            {"action": "found", "memory_id": "sent"},
        ])

        def rank(query):
            queries.append(query)
            return iter(self.memories)

        def decide(prefix, request):
            self.assertEqual(prefix, self.prefix)
            prefix.clear()
            requests.append(request)
            return next(steps)

        def answer(prefix, result):
            self.assertEqual(prefix, self.prefix)
            self.assertEqual(result["memory"]["id"], "sent")
            self.assertNotIn("old", str(result))
            return result["memory"]["detail"]

        output = answer_with_memory(self.prefix, "数电实验三已提交版本", rank,
                                    decide, answer, page_size=1)
        self.assertEqual(queries, ["数电实验三已提交版本"])
        self.assertNotIn("expanded", requests[0])
        self.assertNotIn("expanded", requests[1])
        self.assertEqual(requests[2]["expanded"], {"sent": output})
        self.assertEqual(output, self.memories[1].detail)

    def test_batch_expansion_then_skip_entire_page(self):
        steps = iter([{"action": "expand", "memory_ids": ["old", "sent"]},
                      {"action": "next_page"}])
        requests = []

        def decide(prefix, request):
            requests.append(request)
            return next(steps)

        result = answer_with_memory(self.prefix, "提交版本", lambda _: self.memories,
                                    decide, lambda _, result: result)
        self.assertNotIn("expanded", requests[0])
        self.assertEqual(set(requests[1]["expanded"]), {"old", "sent"})
        self.assertEqual(result["status"], "not_found")
        self.assertNotIn("memory", result)

    def test_related_lookup_keeps_details_behind_expansion(self):
        linked = Memory("linked", "数电实验三｜附件｜已补传", "同一回执下补交截图")
        stages = iter([
            {"action": "expand", "memory_ids": ["old"]},
            {"action": "related", "memory_id": "old"},
            {"action": "expand", "memory_ids": ["linked"]},
            {"action": "found", "memory_id": "linked"},
        ])
        requests = []

        def decide(_, request):
            requests.append(request)
            return next(stages)

        def related(anchor, mode):
            self.assertEqual((anchor, mode), ("old", "hybrid"))
            return [self.memories[0], linked]

        result = answer_with_memory(self.prefix, "附件", lambda _: self.memories,
                                    decide, lambda _, payload: payload,
                                    page_size=1, related=related)
        self.assertEqual(requests[2]["related_candidates"], [{"id": linked.id, "title": linked.title}])
        self.assertNotIn(linked.detail, str(requests[2]))
        self.assertEqual(result["memory"]["id"], linked.id)
        self.assertNotIn(self.memories[0].detail, str(result))

    def test_page_limit_and_clarification(self):
        def answer(prefix, result):
            self.assertEqual(result["status"], "not_found")
            self.assertNotIn("memory", result)
            return result.get("suggested_question", "ask")

        for decision, expected in [
            ({"action": "next_page"}, "ask"),
            ({"action": "clarify", "question": "哪门课？"}, "哪门课？"),
        ]:
            output = answer_with_memory(
                self.prefix, "提交版本", lambda _: iter(self.memories),
                lambda _, request: decision, answer, page_size=1, max_pages=1,
            )
            self.assertEqual(output, expected)

    def test_unverified_hit_gets_one_repair_then_selection_failure(self):
        requests = []

        def decide(_, payload):
            requests.append(payload)
            return {"action": "found", "memory_id": "old"}

        result = answer_with_memory(
            self.prefix, "提交版本", lambda _: self.memories,
            decide, lambda _, result: result, page_size=1,
        )
        self.assertEqual(result["status"], "selection_failed")
        self.assertEqual(len(requests), 2)
        self.assertEqual(requests[0]["candidates"], requests[1]["candidates"])
        self.assertEqual(requests[1]["correction"]["reason"], "requires_expanded_id")

    def test_related_reranks_visible_title_and_keeps_confirmed_support(self):
        requests = []
        choices = iter([
            {"action": "expand", "memory_ids": [1]},
            {"action": "related", "memory_id": "1"},
            {"action": "expand", "memory_ids": ["2"]},
            {"action": "found", "memory_id": "2", "support_id": "1"},
        ])

        def decide(_, payload):
            requests.append(payload)
            return next(choices)

        result = answer_with_memory(
            self.prefix, "提交版本", lambda _: self.memories, decide,
            lambda prefix, payload: (prefix, payload), short_ids=True,
            related=lambda _id, _mode: self.memories,
        )
        self.assertEqual(requests[2]["related_candidates"], [{"id": "2"}])
        self.assertEqual(result[0], self.prefix)
        self.assertEqual(result[1]["memory"]["id"], "sent")
        self.assertEqual(result[1]["support"]["id"], "old")


if __name__ == "__main__":
    unittest.main()
