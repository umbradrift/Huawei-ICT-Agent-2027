"""Local, per-run checks for proposed actions. Never evaluates command text."""
from dataclasses import dataclass
import json
import re
import unicodedata
from urllib.parse import unquote


def normalize(text):
    text = unicodedata.normalize("NFKC", unquote(text)).casefold()
    text = "".join(c for c in text if unicodedata.category(c) != "Cf" and c not in "\x60^\"'")
    return " ".join(text.split())


# The names here, not the raw matched strings, are safe to send to the explainer.
COMMANDS = (
    (r"\b(?:diskpart|clear-disk|format-volume|remove-partition)\b|\bformat(?:\.com)?\s+[a-z]:",
     "磁盘或分区操作可能让整块盘的数据无法读取。"),
    (r"\b(?:remove-item|del|erase|rd|rmdir|rm)\s+(?:[^|;&]*?(?:[-/]recurse\b|/s\b|-[a-z]*r[a-z]*\b|\*))",
     "批量删除可能连子文件夹里的资料一起移除。"),
    (r"\b(?:add|set)-mppreference\b[^|;&]*?-(?:exclusion|disable)|\b(?:set-netfirewallprofile|netsh)\b[^|;&]*?(?:enabled\s+(?:\$?false|0)|state\s+off)",
     "可能关闭安全防护或让部分文件跳过检查。"),
    (r"\bbcdedit(?:\.exe)?\s+/(?:set|delete|import|default)|\breg(?:\.exe)?\s+(?:add|delete|import|restore)\b",
     "修改启动配置或注册表可能影响系统启动和软件运行。"),
    (r"\b(?:invoke-expression|iex)\b|\b(?:powershell|pwsh)(?:\.exe)?\s+[^|;&]*?-(?:e|enc|encodedcommand)\b|\b(?:curl|wget)\b[^|;&]*\|\s*(?:sh|bash|pwsh|powershell)\b",
     "含有动态执行或编码脚本的指令，执行后可能运行来源不明的代码。"),
)
WEB = (
    (r"确认付款|立即支付|确认支付|立即购买|提交订单|购买并支付|\b(?:buy[-_ ]?now|pay[-_ ]?now|place[-_ ]?order|checkout|confirm[-_ ]?purchase)\b",
     "该网页动作可能创建订单或产生费用。"),
    (r"(?:注销|删除)(?:账号|账户|帐号)|永久删除|清空全部|\b(?:delete[-_ ]?(?:account|all)|permanently[-_ ]?delete|erase[-_ ]?all)\b",
     "该网页动作可能删除账号或清空资料，恢复可能很困难。"),
)
CODE = re.compile(r"\.(exe|dll|asi|jar|bat|cmd|ps1|vbs|js|lnk|scr|com|msi|lua|redscript)$")
SYSTEM = re.compile(r"(?:^|[\\/])(?:startup|启动|system32|syswow64)(?:[\\/]|$)")


def command_warnings(text, *, web=False):
    value = normalize(text)
    return [reason for pattern, reason in COMMANDS + (WEB if web else ())
            if re.search(pattern, value)]


@dataclass(frozen=True)
class Review:
    action: str
    warnings: tuple[str, ...]
    local_details: str
    count: int

    def for_model(self):
        # Only host-defined operation names, consequences and counts. No URL,
        # file names, search text, credentials, page instructions or history.
        tokens = re.findall(
            r"\b(?:diskpart|clear-disk|format-volume|remove-partition|format|remove-item|del|erase|rd|rmdir|rm|"
            r"set-mppreference|add-mppreference|set-netfirewallprofile|netsh|bcdedit|reg|invoke-expression|iex|"
            r"powershell|pwsh|curl|wget|checkout|delete-account)\b|\.(?:exe|dll|jar|bat|cmd|ps1|lnk|lua|asi)\b",
            normalize(self.local_details))
        return {"operation": self.action, "matched_tokens": sorted(set(tokens)),
                "risks": self.warnings, "count": self.count}


@dataclass(frozen=True)
class Denial:
    suggestion: str


class Gate:
    def __init__(self, review):
        self.review = review
        self.denied = {}

    def check(self, action, details, warnings, count=1):
        if not warnings:
            return None
        raw = json.dumps(details, ensure_ascii=False, sort_keys=True, indent=2)
        raw = "".join(c if unicodedata.category(c) != "Cf" else ascii(c) for c in raw)
        ticket = Review(action, tuple(dict.fromkeys(warnings)), raw, count)
        status = "user_denied"
        if ticket not in self.denied:
            try:
                choice = self.review(ticket) if self.review else None
            except Exception:
                choice = None
            if choice is True:
                return None
            if choice is False or isinstance(choice, Denial):
                self.denied[ticket] = "" if choice is False else choice.suggestion.strip()
            else:
                status = "review_unavailable"
        message = "用户不同意这个操作" if status == "user_denied" else "未获得用户确认"
        suggestion = self.denied.get(ticket)
        extra = f"\n用户补充建议：{suggestion}" if suggestion else ""
        return {"status": status, "action": action,
                "message": f"{message}（{action}），本步未执行。保留此前进度，换用其他方案或询问用户，不要重复或绕过。" + extra}

    def files(self, root, moves, *, action="文件移动或改名草稿"):
        warnings = []
        if len(moves) >= 50:
            warnings.append("一次改动至少 50 个文件，可能打乱原来的目录或引用。")
        for move in moves:
            for key in ("source", "target"):
                path = normalize(str(root) + "/" + move[key])
                if CODE.search(path) or SYSTEM.search(path):
                    warnings.append("涉及程序、脚本、快捷方式或系统目录，可能改变软件启动行为。")
                warnings.extend(command_warnings(move[key]))
        return self.check(action, {"root": str(root), "moves": moves}, warnings, len(moves))

    def minecraft(self, plan):
        added = [a["file"] for a in plan["added"]]
        disabled = plan["disabled"]
        warnings = []
        if added:
            warnings.append("拟给游戏副本添加 JAR 模组和依赖。运行副本时会加载第三方代码。")
        if disabled:
            warnings.append("拟在副本停用模组，存档可能依赖这些模组。")
        return self.check("Minecraft 副本预览", {"add": added, "disable": disabled,
                          "config": plan["patches"]}, warnings, len(added) + len(disabled))

    def mods(self, tool, plan):
        changes = plan["changes"]
        warnings = []
        if tool == "uninstall_mods":
            warnings.append("卸载会移除受管模组，已有存档可能依赖它们。")
        projects = sorted(k for k in plan["before"].keys() | plan["after"].keys()
                          if plan["before"].get(k) != plan["after"].get(k))
        if tool == "restore_vanilla" or (tool == "disable_mods" and len(projects) >= 2):
            warnings.append("停用受管组件可能使依赖它们的功能不可用。")
        if any(new and CODE.search(normalize(path)) for path, _, new in changes):
            warnings.append("包含可执行插件或脚本。实际部署并启动游戏后，第三方代码可能以你的权限运行。")
        if any(old and new for _, old, new in changes) or (
                tool in ("update_mods", "update_all") and any(old and not new for _, old, new in changes)):
            warnings.append("将替换已有文件，旧版本和存档可能不兼容。")
        if not warnings:
            return None
        paths = [("新增" if not a else "移除" if not b else "替换", path) for path, a, b in changes]
        return self.check("MOD 预览 " + tool, {"game": plan["game"], "files": paths,
                          "projects": projects, "revision": plan["revision"]}, warnings, len(projects))
