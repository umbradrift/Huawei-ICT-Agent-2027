"""Optional Huawei Cloud AgentArts low-code workflow adapter (e.g. Tokyo Homestay Assistant)."""
from dataclasses import dataclass, field
import json
import os
import re
from urllib.error import HTTPError, URLError
from urllib.parse import urlsplit
from urllib.request import Request, build_opener
from uuid import uuid4

from ..model_endpoint import _NoRedirect
from .catalog import Output, Tool

TOKYO_WORKFLOW_ID = "2b6f0551-66e6-4708-99c3-564b3192cd3e"
TOKYO_WORKFLOW_REGION = "cn-southwest-2"


@dataclass(frozen=True)
class WorkflowEndpoint:
    url: str
    key: str = field(repr=False)
    header: str = "Authorization"
    style: str = "direct"

    @classmethod
    def configured(cls, prefix="AGENTARTS_TOKYO_WORKFLOW"):
        from ..model_endpoint import OVERRIDES
        if prefix in OVERRIDES:
            return OVERRIDES[prefix]
        url = os.getenv(prefix + "_ENDPOINT", "").strip()
        secret = os.getenv(prefix + "_API_KEY", "").strip()
        header = os.getenv(prefix + "_API_KEY_HEADER", "Authorization").strip() or "Authorization"
        style = os.getenv(prefix + "_STYLE", "direct").strip().lower() or "direct"
        return cls.checked(url, secret, header, style)

    @classmethod
    def checked(cls, url, secret, header="Authorization", style="direct"):
        url, secret = url.strip(), secret.strip()
        header = (header or "Authorization").strip()
        style = (style or "direct").strip().lower()
        parts = urlsplit(url)
        if (parts.scheme != "https" or not parts.hostname or parts.username is not None
                or parts.fragment or not re.fullmatch(r"[!-~]+", secret)
                or not re.fullmatch(r"[A-Za-z0-9_-]{1,64}", header)
                or style not in ("direct", "inputs")):
            raise ValueError("请配置 AgentArts 工作流调用地址及 API Key（仅支持 HTTPS）。")
        return cls(url, secret, header, style)

    def _headers(self, session):
        headers = {"Content-Type": "application/json", "X-Hw-Agentarts-Session-Id": session}
        if self.header.lower() == "authorization":
            headers["Authorization"] = "Bearer " + self.key
        else:
            headers[self.header] = self.key
        return headers

    def invoke(self, query, session=None):
        if type(query) is not str or not query.strip() or len(query) > 2000:
            raise ValueError("工作流提问须为 1–2000 字的非空文本。")
        sid = session or uuid4().hex
        if not re.fullmatch(r"[a-f0-9]{32}", sid):
            raise ValueError("会话编号无效。")
        payload = {"inputs": {"query": query.strip()}} if self.style == "inputs" else {"query": query.strip()}
        request = Request(self.url, json.dumps(payload, ensure_ascii=False).encode(), self._headers(sid))
        try:
            with build_opener(_NoRedirect()).open(request, timeout=60) as response:
                body = response.read(65537)
        except HTTPError as exc:
            exc.close()
            hint = {401: "请核对工作流 API Key", 403: "请核对工作流访问权限",
                    404: "请核对工作流发布地址与区域", 429: "工作流请求受限，请稍后再试"
                   }.get(exc.code, "请检查 AgentArts 工作流发布状态")
            raise ValueError(f"AgentArts 工作流 HTTP {exc.code}，{hint}。") from None
        except (URLError, OSError):
            raise ValueError("连接 AgentArts 工作流失败或超时，请检查网络与发布地址。") from None
        if len(body) > 65536:
            raise ValueError("AgentArts 工作流响应过大。")
        try:
            data = json.loads(body)
        except (ValueError, RecursionError):
            raise ValueError("AgentArts 工作流未返回有效 JSON。") from None
        text = _extract_text(data)
        if not text:
            raise ValueError("AgentArts 工作流未返回可用回复。")
        return text


def _extract_text(data):
    if isinstance(data, str):
        return data.strip()
    if not isinstance(data, dict):
        return ""
    for key in ("result", "answer", "output", "raw_output", "content", "text"):
        val = data.get(key)
        if isinstance(val, str) and val.strip():
            return val.strip()
    for container in ("outputs", "data", "output"):
        sub = data.get(container)
        if isinstance(sub, dict):
            found = _extract_text(sub)
            if found:
                return found
    return ""


def tokyo_homestay(ctx, query):
    endpoint = WorkflowEndpoint.configured("AGENTARTS_TOKYO_WORKFLOW")
    session_id = getattr(ctx, "task_id", None)
    if not (isinstance(session_id, str) and re.fullmatch(r"[a-f0-9]{32}", session_id)):
        session_id = uuid4().hex
    answer = endpoint.invoke(query, session=session_id)
    summary = answer[:650] + ("…" if len(answer) > 650 else "")
    return Output(
        summary,
        answer,
        {"chars": len(answer)},
    )


def register(catalog):
    catalog.add(
        Tool(
            "tokyo_homestay",
            "work",
            "东京民宿助手（AgentArts 工作流）",
            "东京 民宿 住宿 入住 房东 定价 旅游 东京民宿",
            "network",
            "none",
            "东京民宿知识库与工作流建议摘要",
            {"query": "民宿推荐、入住问题或房东定价建议"},
            help="调用华为云 AgentArts 已提交的「东京民宿助手工作流」（仅发送本次提问，不上传本机文件；需配置 AGENTARTS_TOKYO_WORKFLOW_ENDPOINT 与 API Key）。",
        ),
        tokyo_homestay,
    )
