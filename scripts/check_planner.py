"""Offline build check for the unpacked AgentArts image context. No cloud credentials."""
import asyncio
from uuid import uuid4

import httpx

from src.assistant.runtime import VERSION, create_app, envelope


class ExampleModel:
    calls = 0

    def chat_text(self, messages):
        self.calls += 1
        return '{"action":"ask","question":"请选择目录"}'


async def check():
    model = ExampleModel()
    transport = httpx.ASGITransport(app=create_app(model))
    headers = {"X-Hw-Agentarts-Session-Id": uuid4().hex}
    async with httpx.AsyncClient(transport=transport, base_url="http://localhost",
                                 headers=headers, trust_env=False) as client:
        ping = await client.get("/ping")
        if ping.status_code != 200 or ping.json().get("status") != "Healthy":
            raise RuntimeError("SDK health check failed")
        nonce = uuid4().hex
        echo = await client.post("/invocations", json={"version": VERSION, "probe": nonce})
        if (echo.status_code != 200 or echo.json() != {"version": VERSION, "echo": nonce}
                or model.calls):
            raise RuntimeError("Runtime probe failed")
        state = dict(goal="整理文件", notes=[], hints=[], denied=[], error="", query="",
                     group="", page=0, groups={}, cards=[], more=False, manuals=[], results=[])
        reply = await client.post("/invocations", json=envelope(state))
        expected = {"version": VERSION, "decision": {"action": "ask", "question": "请选择目录"}}
        if reply.status_code != 200 or reply.json() != expected or model.calls != 1:
            raise RuntimeError("Planner contract check failed")
        probe = await client.post("/invocations",json=dict(version=2,probe=nonce))
        if probe.json()!=dict(version=2,echo=nonce,features=["usage","layout","revision"]):
            raise RuntimeError("v2 probe failed")
        payload = dict(version=2,state=state,revision=3,layout="G",call_id=uuid4().hex)
        reply = (await client.post("/invocations",json=payload)).json()
        if (reply.get("call_id")!=payload["call_id"] or reply["revision"]!=3 or
                reply["decision"]!=expected["decision"] or reply["usage"]["quality"]!="unknown" or model.calls!=2):
            raise RuntimeError("v2 planner contract failed")
    print("AgentArts SDK health, probe and simulated planning passed (offline).")


if __name__ == "__main__":
    asyncio.run(check())
