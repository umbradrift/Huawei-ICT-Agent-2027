"""Real local adapters behind offline HTTP fixtures. No hosted calls."""
from io import BytesIO
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from src.assistant.builtin import build
from src.assistant.catalog import Context
from src.assistant.runtime import Runtime,decide
from src.assistant.tasks import Session,Journal,step
from src.assistant.protocol import validate
from src.assistant.outputs import verified_files
from src.assistant import meter
from src.model_endpoint import Endpoint


class OfflineGateway(TestCase):
    def test_replan(self):
        fixtures = [("page_text","提取网页正文","html","<p>演练</p>"),
                    ("sheet_summary","分组汇总","csv","组,姓名\n1,甲\n2,乙"),
                    ("doc_stats","统计字数","md","一份临时测试文档")]
        for key,goal,ext,body in fixtures:
            with self.subTest(key=key),TemporaryDirectory() as folder:
                self.exercise(Path(folder),key,goal,ext,body)

    def exercise(self,root,key,goal,ext,body):
        session = Session.create(Journal(root/"db"),build(),goal)
        rt = Runtime("https://example.invalid/agent","dummy")
        model = Endpoint("https://example.invalid/model","fixture","dummy")
        path = root/("private-file."+ext)
        requests,probes = [],[]
        def post(route,**kw):
            state = json.loads(kw["messages"][-1]["content"])
            self.assertNotIn("private-file",str(state))
            self.assertNotIn(str(root),str(state))
            rows = state["results"]
            if not state["manuals"]:
                reply = dict(action="expand",ids=[key])
            elif not rows or rows[-1]["status"]=="failed":
                reply = dict(action="plan",steps=[step(key,why="重新选择输入" if rows else "本机执行")])
            else:
                reply = dict(action="finish",answer="已核验本机结果",evidence=[rows[-1]["id"]])
            return dict(choices=[{"message":{"content":json.dumps(reply)}}],
                        usage=dict(prompt_tokens=12,prompt_cache_hit_tokens=8,completion_tokens=3))

        def receive(request,timeout):
            payload = json.loads(request.data)
            if "probe" in payload:
                probes.append(payload)
                reply = dict(version=2,echo=payload["probe"],features=["usage","layout","revision"])
            else:
                self.assertEqual(payload["revision"],session.s["rev"])
                self.assertNotIn(payload["call_id"],requests)
                requests.append(payload["call_id"])
                reply = decide(payload,model)
            return BytesIO(json.dumps(reply).encode())

        def ask(state):
            rt.negotiate()
            with meter.stage(session.s["id"],"planner","G","agentarts"):
                return rt.measured(session.s["id"],state,session.s["rev"],"G")

        with patch("src.assistant.runtime.build_opener") as opener,patch.object(Endpoint,"_post",side_effect=post):
            opener.return_value.open = receive
            session.think(ask,provider="agentarts")
            self.assertEqual(session.s["state"],"review")
            self.assertEqual(session.s["results"],[])
            session.perform(Context(root,inputs=(path,),destination=root))
            self.assertEqual(session.s["results"][0]["status"],"failed")
            with self.assertRaises(ValueError):
                validate(dict(action="finish",answer="已完成",evidence=[1]),session.payload())
            session.think(ask,provider="agentarts")
            self.assertEqual(session.s["queue"][0]["why"],"重新选择输入")
            path.write_text(body,encoding="utf8")
            session.perform(Context(root,inputs=(path,),destination=root))
            self.assertEqual(session.s["results"][1]["status"],"ok")
            if key!="doc_stats":
                self.assertTrue(verified_files(session.s["results"][1]["receipt"]))
            session.think(ask,provider="agentarts")
        self.assertEqual(session.s["state"],"done")
        self.assertEqual(session.s["refs"],[2])
        self.assertEqual((len(probes),len(requests)),(1,4))
        self.assertEqual(sum(t["hit"] for t in session.s["planner_trace"]),32)
        self.assertEqual(sum(g["calls"] for g in meter.ledger.summary(session.s["id"]).values()),4)
