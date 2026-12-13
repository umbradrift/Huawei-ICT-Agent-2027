"""Optional AgentArts transport for one planning decision. No device adapters on the server."""
from dataclasses import dataclass, field
import json
import os
import re
from urllib.parse import urlsplit
from urllib.error import HTTPError, URLError
from urllib.request import Request, build_opener
from uuid import uuid4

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
            # Authenticated through the same gateway as planning, without a model call.
            if (type(payload) is dict and set(payload) == {"version", "probe"}
                    and type(payload["version"]) is int and payload["version"] == VERSION
                    and isinstance(payload["probe"], str)
                    and re.fullmatch("[a-f0-9]{32}", payload["probe"])):
                return {"version": VERSION, "echo": payload["probe"]}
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
        url, secret = url.strip(), secret.strip()
        parts = urlsplit(url)
        if (parts.scheme != "https" or not parts.hostname or parts.username is not None or
                parts.fragment or not re.fullmatch(r"/runtimes/[\w.-]+/invocations", parts.path) or
                parts.query and not re.fullmatch(r"endpoint=[\w.-]+", parts.query)
                or not re.fullmatch(r"[!-~]+", secret)):
            raise ValueError("请配置 AgentArts 运行时调用地址及 API Key。")
        return cls(url, secret)

    def _request(self, session, payload):
        if not re.fullmatch("[a-f0-9]{32}", session):
            raise ValueError("任务编号无效。")
        data = json.dumps(payload, ensure_ascii=False).encode()
        request = Request(self.base, data, {"Content-Type": "application/json",
                          "Authorization": "Bearer " + self.key, "X-Hw-Agentarts-Session-Id": session})
        try:
            with build_opener(_NoRedirect()).open(request, timeout=60) as response:
                body = response.read(65537)
        except HTTPError as exc:
            exc.close()
            hint = {401: "请核对入站鉴权与运行时密钥", 403: "请核对访问权限和网络范围",
                    404: "请核对区域、运行时名称和 endpoint", 429: "请求受限，请稍后再试"
                   }.get(exc.code, "请检查网关和运行时状态")
            raise ValueError(f"AgentArts HTTP {exc.code}，{hint}。") from None
        except (URLError, OSError):
            raise ValueError("AgentArts 连接失败或超时，请检查网络与运行时地址。") from None
        if len(body) > 65536:
            raise ValueError("规划响应过大。")
        try:
            result = json.loads(body)
        except (ValueError, RecursionError):
            raise ValueError("AgentArts 未返回有效 JSON，请检查调用地址。") from None
        if (type(result) is not dict or type(result.get("version")) is not int
                or result["version"] != VERSION):
            raise ValueError("AgentArts 规划协议不匹配，请核对部署版本。")
        return result

    def probe(self):
        nonce = uuid4().hex
        reply = self._request(uuid4().hex, {"version": VERSION, "probe": nonce})
        if reply != {"version": VERSION, "echo": nonce}:
            raise ValueError("未收到匹配的运行时回执，请检查部署版本是否支持自检。")
        return f"AgentArts 规划服务协议 v{VERSION} 回执匹配。未调用模型或设备工具。"

    def invoke(self, session, state):
        result = self._request(session, envelope(state))
        if result.get("error") == "planner_unavailable":
            raise ValueError("已连接运行时，规划失败。请检查输入和服务端模型配置。")
        if set(result) != {"version", "decision"} or type(result["decision"]) is not dict:
            raise ValueError("规划服务未返回有效结果。")
        return result["decision"]  # Still subject to Session.decide, validate and user review.


if __name__ == "__main__":
    create_app().run()
