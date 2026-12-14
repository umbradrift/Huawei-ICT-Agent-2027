"""Text, vision and embedding transport without desktop dependencies."""
from base64 import b64encode
from dataclasses import dataclass, field
import json
import os
from urllib.error import HTTPError, URLError
from urllib.parse import urlsplit
from urllib.request import HTTPRedirectHandler, ProxyHandler, Request, build_opener

_LOOPBACK = ("localhost", "127.0.0.1", "::1")


class _NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


# Session overrides never enter os.environ, child processes or persistent storage.
OVERRIDES = {}


@dataclass(frozen=True)
class Endpoint:
    base: str
    model: str
    key: str = field(repr=False)
    purpose: str = field(default="model",compare=False)

    @classmethod
    def configured(cls, prefix):
        if prefix in OVERRIDES:
            return OVERRIDES[prefix]
        base = os.environ.get(prefix + "_BASE_URL", "").strip().rstrip("/")
        model = os.environ.get(prefix + "_MODEL", "").strip()
        key = os.environ.get(prefix + "_API_KEY", "").strip()
        return cls.checked(base,model,key,prefix)

    @classmethod
    def checked(cls,base,model,key,prefix="ICT_CHAT"):
        base = base.strip().rstrip("/")
        if not base or not model:
            raise ValueError(f"请配置 {prefix}_BASE_URL 和 {prefix}_MODEL。")
        parts = urlsplit(base)
        local = parts.hostname in _LOOPBACK
        if (not parts.hostname or parts.username or parts.password or parts.query or parts.fragment
                or (parts.scheme != "https" and not (local and parts.scheme == "http"))):
            raise ValueError("模型端点须使用 HTTPS，回环地址可使用 HTTP。")
        if not key and not local:
            raise ValueError(f"请配置 {prefix}_API_KEY。")
        return cls(base, model, key, prefix if prefix in {"ICT_CHAT","ICT_VISION","ICT_SEARCH_AUDIT","ICT_BROWSER_AUDIT","ICT_EMBEDDING"} else "model")

    def post(self, route, **parameters):
        from .assistant.meter import attempt
        purpose = "embedding" if route=="/embeddings" else self.purpose
        with attempt(self.model,purpose) as sample:
            reply = self._post(route,**parameters)
            if isinstance(reply,dict):
                sample["usage"] = reply.get("usage")
            return reply

    def _post(self, route, **parameters):
        headers = {"Content-Type": "application/json"}
        if self.key:
            headers["Authorization"] = "Bearer " + self.key
        request = Request(self.base + route, json.dumps({"model": self.model, **parameters}).encode(),
                          headers=headers, method="POST")
        handlers = [_NoRedirect()]
        if urlsplit(self.base).hostname in _LOOPBACK:
            handlers.append(ProxyHandler({}))
        try:
            with build_opener(*handlers).open(request, timeout=40) as response:
                data = response.read(2 * 1024 * 1024 + 1)
        except HTTPError as error:
            raise ValueError(f"模型接口返回 HTTP {error.code}。") from None
        except (URLError, TimeoutError, OSError):
            raise ValueError("连接模型接口失败或超时。") from None
        if len(data) > 2 * 1024 * 1024:
            raise ValueError("模型返回内容过大。")
        return json.loads(data)

    def vision(self, instruction, question, mime, image):
        return self.chat_text([
            {"role": "system", "content": instruction},
            {"role": "user", "content": [
                {"type": "text", "text": question},
                {"type": "image_url", "image_url": {
                    "url": f"data:{mime};base64,{b64encode(image).decode('ascii')}",
                }},
            ]},
        ])

    def chat_text(self, messages):
        reply = self.post("/chat/completions", messages=messages)
        try:
            return reply["choices"][0]["message"]["content"]
        except (TypeError, KeyError, IndexError):
            raise ValueError("视觉模型没有返回文本。") from None

    def embed(self, text):
        reply = self.post("/embeddings", input=text)
        try:
            return reply["data"][0]["embedding"]
        except (TypeError, KeyError, IndexError):
            raise ValueError("向量接口没有返回向量。") from None
