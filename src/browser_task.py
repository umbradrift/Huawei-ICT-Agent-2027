"""Bounded, audited browser tasks with a replaceable browser backend."""
from copy import deepcopy
from dataclasses import dataclass
import ipaddress
import json
import re
from urllib.parse import urlsplit

from .action_review import Gate, command_warnings
from .search_audit import AuditVerdict, SearchAuditRejected


class BrowserScope:
    def __init__(self, start_url, extra_origins=()):
        self.start_url = start_url
        self.origins = frozenset(self._origin(url) for url in (start_url, *extra_origins))
        if not self.origins or len(self.origins) > 8:
            raise ValueError("一次最多授权 8 个公开网站。")

    @staticmethod
    def _origin(url):
        message = "请提供公开网站的 HTTPS 地址。"
        if (not isinstance(url, str) or len(url) > 3000 or "\\" in url
                or any(ord(char) <= 32 for char in url)):
            raise ValueError(message)
        parts = urlsplit(url)
        host = parts.hostname
        if (parts.scheme != "https" or not host or parts.username is not None or parts.password is not None
                or parts.port not in (None, 443)):
            raise ValueError(message)
        host = host.encode("idna").decode("ascii").lower().rstrip(".")
        try:
            ipaddress.ip_address(host)
        except ValueError:
            pass
        else:
            raise ValueError(message)
        labels = host.split(".")
        if (len(labels) < 2 or labels[-1].isdigit()
                or labels[-1] in ("local", "localhost", "internal", "lan", "onion")
                or any(not re.fullmatch("[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?", label) for label in labels)):
            raise ValueError(message)
        return host

    def allows(self, url):
        try:
            return self._origin(url) in self.origins
        except (ValueError, UnicodeError):
            return False

    def permits_request(self, url, method):
        return method in ("GET", "HEAD") and self.allows(url)


@dataclass(frozen=True)
class BrowserTaskResult:
    answer: str
    pages: tuple[str, ...]
    steps: int
    excerpts: tuple[dict, ...] = ()


def check_control(gate, view, control, targets, action, value=""):
    details = {"page": view["url"], "label": control.get("label", ""),
               "target": targets[control["id"]], "value": value}
    warnings = [risk for key in ("label", "target", "value")
                for risk in command_warnings(details[key], web=True)]
    return gate.check(action, details, warnings)


def run_browser_task(browser, scope, question, decide, auditor, *, max_steps=12, allowed_inputs=None, review=None):
    """Execute model decisions against IDs from the current audited view."""
    if not isinstance(question, str) or not 1 <= len(question.strip()) <= 3000:
        raise ValueError("请填写 1 至 3000 字的网页任务。")
    if type(max_steps) is not int or not 1 <= max_steps <= 20:
        raise ValueError("网页步骤上限无效。")
    browser.open(scope.start_url)
    gate = Gate(review)
    visited = []
    events = []
    facts = []
    offset = 0
    for step in range(max_steps + 1):
        view = deepcopy(browser.snapshot(offset))
        if not scope.allows(view["url"]):
            raise ValueError("当前页面在授权网站范围之外。")
        # Keep form targets/link destinations local. They may contain tokens.
        targets = {c["id"]: c.pop("_target", "") for c in view["controls"]}
        exact_view = json.dumps(view, ensure_ascii=False)
        verdict = auditor.review(exact_view)
        if verdict is not AuditVerdict.ALLOW:
            raise SearchAuditRejected(verdict)
        if view["url"] not in visited:
            visited.append(view["url"])
        action = deepcopy(decide({"task": question.strip(), "allowed_hosts": sorted(scope.origins),
                         "page": view, "events": list(events), "facts": list(facts),
                         "remaining": max_steps - step}))
        if not isinstance(action, dict):
            raise ValueError("模型未返回可执行的网页动作。")
        name = action.get("action")
        if name == "answer" and action.keys() == {"action", "text"}:
            text = action["text"]
            if not isinstance(text, str) or not 1 <= len(text.strip()) <= 8000:
                raise ValueError("网页任务答复为空或过长。")
            return BrowserTaskResult(text.strip(), tuple(visited), step, tuple(facts))
        if step == max_steps:
            break
        denied = None
        controls = {item["id"]: item for item in view["controls"]}
        control = controls.get(action.get("id")) if isinstance(action.get("id"), str) else None
        if name == "open" and action.keys() == {"action", "url"} and scope.allows(action["url"]):
            denied = gate.check("打开网页", action, command_warnings(action["url"], web=True))
            if not denied:
                browser.open(action["url"])
        elif name == "click" and action.keys() == {"action", "id"} and control and "click" in control["actions"]:
            denied = check_control(gate, view, control, targets, "点击网页控件")
            if not denied:
                browser.click(action["id"])
        elif (name == "fill" and action.keys() == {"action", "id", "text"} and control
              and "fill" in control["actions"] and isinstance(action["text"], str)
              and len(action["text"]) <= 160 and all(ord(char) >= 32 for char in action["text"])
              and (allowed_inputs is None or action["text"] in allowed_inputs)):
            denied = check_control(gate, view, control, targets, "填写网页", action["text"])
            if not denied:
                browser.fill(action["id"], action["text"])
        elif (name == "select" and action.keys() == {"action", "id", "option"} and control
              and "select" in control["actions"] and action["option"] in control.get("options", ())):
            denied = check_control(gate, view, control, targets, "选择网页选项", action["option"])
            if not denied:
                browser.select(action["id"], action["option"])
        elif name == "enter" and action.keys() == {"action", "id"} and control and "fill" in control["actions"]:
            denied = check_control(gate, view, control, targets, "网页回车提交")
            if not denied:
                browser.enter(action["id"])
        elif name == "scroll" and action.keys() == {"action"}:
            browser.scroll()
        elif name == "back" and action.keys() == {"action"}:
            browser.back()
        elif name == "wait" and action.keys() == {"action"}:
            browser.wait()
        elif name == "read_more" and action.keys() == {"action"} and view["has_more"]:
            offset += len(view["text"])
            events.append(name)
            continue
        elif (name == "keep_excerpt" and action.keys() == {"action", "text"}
              and isinstance(action["text"], str) and 1 <= len(action["text"].strip()) <= 300
              and action["text"].strip() in view["text"] and len(facts) < 5):
            fact = {"url": view["url"], "text": action["text"].strip()}
            if fact not in facts:
                facts.append(fact)
            events.append(name)
            continue
        else:
            raise ValueError("网页动作无效、控件已过期或超出授权范围。")
        if denied:
            events.append(denied["message"])
            continue
        offset = 0
        # Old observations are dropped except for exact, bounded excerpts.
        events.append(name)
    raise ValueError("已达到网页操作上限。可缩小任务或提供更具体的页面地址。")
