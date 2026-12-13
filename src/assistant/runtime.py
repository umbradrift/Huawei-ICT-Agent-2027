"""Optional AgentArts transport for one planning decision. No device adapters on the server."""
from dataclasses import dataclass, field
import json
import os
import re
from urllib.parse import urlsplit
from urllib.request import Request, build_opener

from ..screenshot_assistant import Endpoint, _NoRedirect
from .tasks import PROMPT

VERSION = 1
FIELDS = {"goal", "notes", "hints", "denied", "error", "query", "group", "page",
          "groups", "cards", "more", "manuals", "results"}


def envelope(state):
    if (type(state) is not dict or set(state) != FIELDS or len(state["manuals"]) > 6 or
            len(state["cards"]) > 8 or len(state["results"]) > 40 or len(state["hints"]) > 3):
        raise ValueError("不支持的规划请求。")
    for row in state["results"]:
        if set(row) != {"id", "tool", "status", "fact", "metrics", "at", "file_count"}:
            raise ValueError("结果只能包含规划摘要。")
    if len(json.dumps(state, ensure_ascii=False).encode()) > 256*1024:
        raise ValueError("规划上下文过长，请拆分任务。")
    return {"version": VERSION, "state": state}


def decide(payload, model=None):
    if (not isinstance(payload, dict) or set(payload) != {"version", "state"}
            or payload["version"] != VERSION):
        raise ValueError("规划协议版本不符。")
    state = envelope(payload["state"])["state"]
    endpoint = model or Endpoint.configured("ICT_CHAT")
    messages = [{"role": "system", "content": PROMPT},
                {"role": "user", "content": json.dumps(state, ensure_ascii=False)}]
    raw = endpoint.chat_text(messages).strip()
    if raw.startswith(("~~~", "```")) and raw.endswith(raw[:3]):
        raw = raw.split("\n", 1)[-1][:-3].strip()
    return {"version": VERSION, "decision": json.loads(raw)}


def create_app(model=None):
    from agentarts.sdk import AgentArtsRuntimeApp
    app = AgentArtsRuntimeApp()

    @app.entrypoint
    def plan(payload, context):
        try:
            return decide(payload, model)
        except Exception:
            # No provider exception, endpoint secrets or task content in the response.
            return {"version": VERSION, "error": "planner_unavailable"}

    return app


@dataclass(frozen=True)
class Runtime:
    base: str
    key: str = field(repr=False)
    model: str = "AgentArts 规划服务（由服务端调用配置的文本模型）"

    @classmethod
    def configured(cls):
        from ..screenshot_assistant import OVERRIDES
        if "AGENTARTS_RUNTIME" in OVERRIDES:
            return OVERRIDES["AGENTARTS_RUNTIME"]
        url = os.getenv("AGENTARTS_RUNTIME_ENDPOINT", "").strip()
        secret = os.getenv("AGENTARTS_RUNTIME_API_KEY", "").strip()
        return cls.checked(url,secret)

    @classmethod
    def checked(cls,url,secret):
        parts = urlsplit(url)
        if (parts.scheme != "https" or not parts.hostname or parts.username is not None or
                parts.fragment or not re.fullmatch(r"/runtimes/[\w.-]+/invocations", parts.path) or
                parts.query and not re.fullmatch(r"endpoint=[\w.-]+", parts.query) or not secret):
            raise ValueError("请配置 AgentArts 运行时调用地址及 API Key。")
        return cls(url, secret)

    def invoke(self, session, state):
        if not re.fullmatch("[a-f0-9]{32}", session):
            raise ValueError("任务编号无效。")
        data = json.dumps(envelope(state), ensure_ascii=False).encode()
        request = Request(self.base, data, {"Content-Type": "application/json",
                          "Authorization": "Bearer " + self.key, "X-Hw-Agentarts-Session-Id": session})
        with build_opener(_NoRedirect()).open(request, timeout=60) as response:
            body = response.read(65537)
        if len(body) > 65536:
            raise ValueError("规划响应过大。")
        result = json.loads(body)
        if result.get("version") != VERSION or "decision" not in result:
            raise ValueError("规划服务未返回有效结果。")
        return result["decision"]  # Still subject to Session.decide, validate and user review.


if __name__ == "__main__":
    create_app().run()
