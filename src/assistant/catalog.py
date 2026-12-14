"""The catalog contains descriptions, never callbacks or live authority."""
from dataclasses import dataclass, field
import re
import unicodedata

GROUPS = {
    "system": "电脑诊断、网络、外设、进程与设置",
    "apps": "窗口、应用、软件迁移与开发环境",
    "files": "查找整理、空间、备份、下载与压缩",
    "media": "文档、图像、OCR、音视频",
    "game": "游戏手册、性能、MOD、存档与配置",
    "work": "办公与学习、浏览器、桌面、剪贴板、通知与记忆",
}
MODES = {"read": "只读", "create": "生成新副本", "panel": "转交专项助手",
         "network": "联网", "window": "操作窗口", "launch": "启动程序"}
RISKS = {"read": "读取范围内的本机信息", "create": "占用磁盘，副本可能含私人内容",
         "panel": "专项窗口可能有写入或外发动作，另行授权", "network": "向外部服务发出请求",
         "window": "改变窗口位置或焦点", "launch": "启动本机进程，可能改变本机状态"}
INPUTS = {"app": "从本机已安装的打包应用中选择", "none": "无需选择", "folder": "选择一个本机目录", "files": "逐次选择输入文件",
          "output": "选择输出目录", "convert": "选择输入文件和输出目录", "url": "用户填写网址、选输出目录",
          "clip": "手动导入剪贴板文字", "window": "从实时列表选择窗口", "vision": "指定窗口或截图，预览并单次授权",
          "notifications": "手动粘贴通知文本", "screen": "选择一张截图",
          "restore": "选择备份和新输出位置"}


@dataclass(frozen=True)
class Tool:
    key: str
    group: str
    title: str
    aliases: str
    mode: str
    source: str
    result: str
    args: dict = field(default_factory=dict)
    help: str = ""

    def manual(self):
        return dict(id=self.key, name=self.title, effect=MODES[self.mode],
                    input=INPUTS[self.source], risk=RISKS[self.mode], args=self.args, output=self.result,
                    confirmation="必须由用户在当前任务中确认",
                    undo="核对清单后移至撤回区" if self.mode == "create" or self.key == "download" else
                         "按专项工具规则" if self.mode == "panel" else "无自动撤销",
                    on_error="保留已完成结果，询问用户或选择替代工具", limits=self.help)

    def validate(self, args):
        if type(args) is not dict or set(args) != set(self.args):
            raise ValueError("工具参数缺失或包含额外字段。")
        for name, spec in self.args.items():
            v = args[name]
            if isinstance(spec, tuple):
                ok = type(v) is str and v in spec
            elif isinstance(spec, list):
                ok = type(v) is int and spec[0] <= v <= spec[1]
            else:
                ok = type(v) is str and v.isprintable() and 0 < len(v.strip()) <= 100
            if not ok:
                raise ValueError("参数不符合工具说明。")
        return self


def normalize(text):
    return re.sub(r"\s+", "", unicodedata.normalize("NFKC", text).casefold())


class Catalog:
    def __init__(self):
        self.tools = {}
        self.handlers = {}

    def add(self, tool, handler):
        if (tool.key in self.tools or not re.fullmatch(r"[a-z][a-z_]{1,39}", tool.key)
                or tool.group not in GROUPS or tool.source not in INPUTS or tool.mode not in MODES
                or not callable(handler)):
            raise ValueError("无效或重复的工具注册。")
        self.tools[tool.key] = tool
        self.handlers[tool.key] = handler

    def search(self, query, group="", page=0, *, all_cards=False):
        if (type(query) is not str or len(query) > 4000 or not isinstance(group, str)
                or group and group not in GROUPS or type(page) is not int or page < 0):
            raise ValueError("无效检索范围。")
        q = normalize(query)

        pairs = {q[i:i+2] for i in range(len(q)-1)}

        from ..desk.planning import relevance

        def score(t):
            words = set(map(normalize, [t.key, t.title, *t.aliases.split()]))
            hits = sum(4 + min(len(w), 10) for w in words if w in q)
            return (250 if q in words else 0) + relevance(q,t) + hits + sum(1 for w in words for i in range(len(w)-1) if w[i:i+2] in pairs)

        ranked = sorted((t for t in self.tools.values() if not group or t.group == group),
                        key=score, reverse=True)
        start = 8 * page
        page_rows = ranked if all_cards else ranked[start:start+8]
        return {"cards": [{"id": t.key, "name": t.title, "group": t.group, "effect": MODES[t.mode]}
                          for t in page_rows], "more": len(ranked) > start+8}

    def require(self, key, args):
        if type(key) is not str or key not in self.tools:
            raise ValueError("未知工具。")
        return self.tools[key].validate(args)

    def execute(self, key, args, context):
        tool = self.require(key, args)
        if tool.mode == "panel":
            raise ValueError("专项助手需要前台交接。")
        return self.handlers[key](context, **args)


@dataclass
class Output:
    fact: str
    local: str = ""
    metrics: dict = field(default_factory=dict)
    receipt: dict = field(default_factory=dict)
    status: str = "ok"
    candidates: tuple = ()  # Ephemeral (path, identity) pairs from an authorized search.


@dataclass
class Context:
    data: object
    reader: object = None
    log: object = None
    binding: object = None
    root: object = None
    inputs: tuple = ()
    destination: object = None
    text: str = ""
    window: object = None
    cancel: object = lambda: False
    token: str = ""
    vision: object = None
    preview: bytes = b""
    identities: dict = field(default_factory=dict)
    hashes: dict = field(default_factory=dict)
    reuse_result: int = 0
    sources: tuple = ()

    def verify(self, path, info, digest):
        from ..file_agent import _identity
        if (self.identities and self.identities.get(path) != _identity(info) or
                self.hashes and self.hashes.get(path) != digest):
            raise ValueError("输入与交接记录不符，请重新选择。")

    def check(self):
        if self.cancel():
            raise InterruptedError("已停止")
