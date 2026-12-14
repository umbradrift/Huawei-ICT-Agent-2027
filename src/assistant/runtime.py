"""Optional AgentArts transport for one planning decision. No device adapters on the server."""
from dataclasses import dataclass, field
import json
import os
import re
from urllib.parse import urlsplit
from urllib.error import HTTPError, URLError
from urllib.request import Request, build_opener
from uuid import uuid4

from ..model_endpoint import Endpoint, _NoRedirect
from .protocol import PROMPT, validate
from . import meter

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
    if len(meter.encode(state,"A").encode()) > 256*1024:
        raise ValueError("规划上下文过长，请拆分任务。")
    return {"version": VERSION, "state": state}


def check_summary(state):
    """No local receipts, candidate paths, permission objects or raw memory IDs."""
    envelope(state)
    def require(test):
        if not test:
            raise ValueError("规划摘要包含未声明字段或不兼容的值。")
    for field in ("notes","denied","cards","manuals","hints","results"):
        require(type(state[field])==list)
    require(type(state["groups"])==dict and all(type(k)==type(v)==str for k,v in state["groups"].items()))
    require(type(state["more"])==bool and type(state["page"])==int and state["page"]>=0)
    require(all(type(t)==str for t in (state["goal"],state["error"],state["group"],state["query"],
                                        *state["notes"],*state["denied"])))
    schemas = {"cards":"id name group effect","hints":"kind title detail",
               "manuals":"id name effect input risk args output confirmation undo on_error limits"}
    for key,fields in schemas.items():
        for item in state[key]:
            require(type(item)==dict and set(item)==set(fields.split()))
            require(all(type(value)==str for name,value in item.items() if name!="args"))
            if key=="manuals":
                require(type(item["args"])==dict)
                for name,spec in item["args"].items():
                    require(type(name)==str and (type(spec)==str or
                            type(spec) in (tuple,list) and all(type(x) in (int,str) for x in spec)))
    for i,row in enumerate(state["results"],1):
        require(type(row["id"])==int and row["id"]==i and type(row["file_count"])==int and row["file_count"]>=0)
        require(all(type(row[k])==str for k in ("tool","status","fact","at")))
        require(type(row["metrics"])==dict)
        for k,v in row["metrics"].items():
            require(type(k)==str)
            if type(v)==list:
                require(len(v)<=100 and all(type(x) in (int,float) or
                        (k=="missing" and x in ("python","pip","git","node","npm","java","javac")) for x in v))
            else:
                require(type(v) in (int,float,bool,type(None)))


def decide(payload, model=None):
    if type(payload)!=dict or type(payload.get("version"))!=int or payload["version"] not in (1,2):
        raise ValueError("规划协议版本不符。")
    v2 = payload["version"]==2
    if set(payload)!=({"version","state","revision","layout","call_id"} if v2 else {"version","state"}):
        raise ValueError("规划协议字段不符。")
    if v2 and (type(payload["revision"])!=int or payload["revision"]<0 or
               payload["layout"] not in ("A","G") or type(payload["call_id"])!=str or
               not re.fullmatch("[0-9a-f]{32}",payload["call_id"])):
        raise ValueError("请求标识无效")
    state = envelope(payload["state"])["state"]
    if v2:
        check_summary(state)
    endpoint = model or Endpoint.configured("ICT_CHAT")
    messages = [{"role": "system", "content": PROMPT},
                {"role": "user", "content": meter.encode(state,payload.get("layout","A"))}]
    usage = meter.normalize(None)
    with meter.stage(None,"planner",payload.get("layout","A"),"server",usage):
        raw = endpoint.chat_text(messages).strip()
    if raw.startswith(("~~~", "```")) and raw.endswith(raw[:3]):
        raw = raw.split("\n", 1)[-1][:-3].strip()
    decision = json.loads(raw)
    if v2:
        validate(decision,state)
        return dict(version=2,decision=decision,revision=payload["revision"],call_id=payload["call_id"],usage=usage)
    return {"version": VERSION, "decision": decision}


def create_app(model=None):
    from agentarts.sdk import AgentArtsRuntimeApp
    app = AgentArtsRuntimeApp()

    @app.entrypoint
    def plan(payload, context):
        try:
            if isinstance(payload, str):
                payload = json.loads(payload)
            # Authenticated through the same gateway as planning, without a model call.
            if (type(payload) is dict and set(payload) == {"version", "probe"}
                    and type(payload["version"]) is int and payload["version"] == VERSION
                    and isinstance(payload["probe"], str)
                    and re.fullmatch("[a-f0-9]{32}", payload["probe"])):
                return {"version": VERSION, "echo": payload["probe"]}
            if (type(payload)==dict and set(payload)=={"version","probe"} and
                    type(payload["version"])==int and payload["version"]==2 and
                    type(payload["probe"])==str and re.fullmatch("[0-9a-f]{32}",payload["probe"])):
                return dict(version=2,echo=payload["probe"],features=["usage","layout","revision"])
            return decide(payload, model)
        except Exception:
            # No provider exception, endpoint secrets or task content in the response.
            return {"version": 2 if type(payload)==dict and payload.get("version")==2 else VERSION, "error": "planner_unavailable"}

    return app


@dataclass(frozen=True)
class Runtime:
    base: str
    key: str = field(repr=False)
    model: str = "AgentArts 规划服务（由服务端调用配置的文本模型）"
    header: str = "Authorization"

    @classmethod
    def configured(cls):
        from ..model_endpoint import OVERRIDES
        if "AGENTARTS_RUNTIME" in OVERRIDES:
            return OVERRIDES["AGENTARTS_RUNTIME"]
        url = os.getenv("AGENTARTS_RUNTIME_ENDPOINT", "").strip()
        secret = os.getenv("AGENTARTS_RUNTIME_API_KEY", "").strip()
        header = os.getenv("AGENTARTS_RUNTIME_API_KEY_HEADER", "Authorization").strip() or "Authorization"
        return cls.checked(url, secret, header)

    @classmethod
    def checked(cls, url, secret, header="Authorization"):
        url, secret = url.strip(), secret.strip()
        header = (header or "Authorization").strip()
        parts = urlsplit(url)
        if (parts.scheme != "https" or not parts.hostname or parts.username is not None or
                parts.fragment or not re.fullmatch(r"/runtimes/[\w.-]+/invocations", parts.path) or
                parts.query and not re.fullmatch(r"endpoint=[\w.-]+", parts.query)
                or not re.fullmatch(r"[!-~]+", secret)
                or not re.fullmatch(r"[A-Za-z0-9_-]{1,64}", header)):
            raise ValueError("请配置 AgentArts 运行时调用地址及 API Key。")
        return cls(url, secret, header=header)

    def _auth_headers(self, session):
        headers = {"Content-Type": "application/json", "X-Hw-Agentarts-Session-Id": session}
        if self.header.lower() == "authorization":
            headers["Authorization"] = "Bearer " + self.key
        else:
            headers[self.header] = self.key
        return headers

    def _request(self, session, payload):
        if not re.fullmatch("[a-f0-9]{32}", session):
            raise ValueError("任务编号无效。")
        data = json.dumps(payload, ensure_ascii=False).encode()
        request = Request(self.base, data, self._auth_headers(session))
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
        # Unwrap single-level gateway envelope (e.g. {"output": {...}} or {"result": {...}}) if present.
        if type(result) is dict and "version" not in result:
            for key in ("output", "result", "data", "body"):
                inner = result.get(key)
                if type(inner) is str:
                    try:
                        inner = json.loads(inner)
                    except (ValueError, RecursionError):
                        inner = None
                if type(inner) is dict and "version" in inner:
                    result = inner
                    break
        if (type(result) is not dict or type(result.get("version")) is not int
                or result["version"] != payload["version"]):
            raise ValueError("AgentArts 规划协议不匹配，请核对部署版本。")
        return result

    def probe(self):
        nonce = uuid4().hex
        reply = self._request(uuid4().hex, {"version": VERSION, "probe": nonce})
        if reply != {"version": VERSION, "echo": nonce}:
            raise ValueError("未收到匹配的运行时回执，请检查部署版本是否支持自检。")
        return f"AgentArts 规划服务协议 v{VERSION} 回执匹配。未调用模型或设备工具。"

    def negotiate(self):
        if getattr(self,"_negotiated",False):
            return
        nonce = uuid4().hex
        result = self._request(uuid4().hex,dict(version=2,probe=nonce))
        if result!=dict(version=2,echo=nonce,features=["usage","layout","revision"]):
            raise ValueError("服务不支持 v2，请核对部署版本。")

        object.__setattr__(self,"_negotiated",True)

    def measured(self,session,state,revision,layout):
        check_summary(state)
        key = uuid4().hex
        payload = dict(envelope(state),version=2,revision=revision,call_id=key,layout=layout)
        with meter.attempt(self.model,"planner") as sample:
            result = self._request(session,payload)
            if (result.get("version")!=2 or set(result)!={"version","decision","usage","revision","call_id"} or
                    result["call_id"]!=key or type(result["revision"])!=int or result["revision"]!=revision
                    or type(result["decision"])!=dict):
                raise ValueError("规划回复与任务不匹配")
            validate(result["decision"],state)
            u = result["usage"]
            if type(u)!=dict or set(u)!={"input","output","hit","quality"}:
                raise ValueError("计量格式错误")
            raw = dict(prompt_tokens=u["input"],completion_tokens=u["output"],prompt_cache_hit_tokens=u["hit"])
            if u!=meter.normalize(raw) and u!=meter.normalize({"prompt_tokens":-1}):
                raise ValueError("计量数值不一致")
            sample["usage"] = raw if u["quality"]!="invalid" else {"prompt_tokens":-1}
            return result["decision"]

    def invoke(self, session, state):
        result = self._request(session, envelope(state))
        if result.get("error") == "planner_unavailable":
            raise ValueError("已连接运行时，规划失败。请检查输入和服务端模型配置。")
        if set(result) != {"version", "decision"} or type(result["decision"]) is not dict:
            raise ValueError("规划服务未返回有效结果。")
        return result["decision"]  # Still subject to Session.decide, validate and user review.


if __name__ == "__main__":
    create_app().run(host=os.getenv("AGENTARTS_BIND_IP", "0.0.0.0"), port=int(os.getenv("PORT", "8080")))
