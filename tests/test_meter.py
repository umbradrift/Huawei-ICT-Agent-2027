import unittest
import json
from unittest.mock import patch
from src.assistant import meter as m
from src.assistant.runtime import Runtime, decide
from src.screenshot_assistant import Endpoint


class Meter(unittest.TestCase):
    def setUp(self):
        m.ledger.reset()
        self.addCleanup(m.ledger.reset)

    def test_usage(self):
        self.assertEqual(m.normalize(dict(prompt_cache_hit_tokens=8,prompt_cache_miss_tokens=2))["input"],10)
        for x in (True,-1,11,1.5):
            self.assertEqual(m.normalize(dict(prompt_tokens=10,prompt_cache_hit_tokens=x))["quality"],"invalid")
        self.assertEqual(m.normalize(dict(prompt_tokens=3,prompt_tokens_details=dict(cached_tokens=0)))["hit"],0)
        self.assertEqual(m.normalize({})["quality"],"unknown")

    def test_ledger(self):
        with m.stage("private","planner"):
            for n,h in [(10,5),(20,1),(None,9)]:
                with m.attempt("secret","") as v:
                    v["usage"]=dict(prompt_tokens=n,prompt_cache_hit_tokens=h)
            with self.assertRaises(TimeoutError),m.attempt("secret",""):
                raise TimeoutError
        self.assertIn("20.0%",m.ledger.report("private"))
        self.assertNotIn("secret",m.ledger.report())
        self.assertNotIn("private",json.dumps(m.ledger.summary()))
        key,row=next(iter(m.ledger.rows.items()))
        m.ledger.add(key,row,m.ledger.generation)
        self.assertEqual(len(m.ledger.rows),4)
        with m.attempt("secret",""):
            m.ledger.reset()
        self.assertFalse(m.ledger.rows)

    def test_direct_layout_only_changes_encoding(self):
        from src.desktop_forms import structured
        from unittest.mock import Mock
        endpoint = Mock()
        endpoint.chat_text.return_value = '{"action":"ask","question":"确认"}'
        data = dict.fromkeys(reversed(m.FIELDS),[])
        for layout in ("A","G"):
            structured(endpoint,"固定提示",data,layout=layout)
        a,g = [call.args[0] for call in endpoint.chat_text.call_args_list]
        self.assertEqual(a[0],g[0])
        self.assertEqual(json.loads(a[1]["content"]),json.loads(g[1]["content"]))
        self.assertLess(len(g[1]["content"]),len(a[1]["content"]))

    def test_replay(self):
        data=dict.fromkeys(m.FIELDS,[])
        data.update(goal="演练",group="",groups={},query="",page=0,more=False,error="")
        self.assertEqual(json.loads(m.encode(data,"G")),data)
        rt=Runtime("https://example.invalid","dummy")
        model=Endpoint("local","secret","key")
        reply=dict(choices=[dict(message=dict(content='{"action":"ask","question":"确认"}'))],usage=dict(prompt_tokens=10,prompt_cache_hit_tokens=7))
        with patch.object(Endpoint,"_post",return_value=reply),patch.object(Runtime,"_request",side_effect=lambda s,p:decide(p,model)):
            self.assertEqual(rt.measured("s",data,3,"G"),dict(action="ask",question="确认"))
        self.assertEqual(len(m.ledger.rows),1)
        self.assertIn("70.0%",m.ledger.report())
        with patch.object(Runtime,"_request",return_value=dict(version=2,revision=1,call_id="bad",usage={},decision={})):
            with self.assertRaises(ValueError):
                rt.measured("s",data,3,"A")
