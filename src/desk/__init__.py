"""Desktop menu and task catalog share one registry."""
import importlib

TOOLS = {
    "sight": ("看屏与指向助手","屏幕指向 屏幕提问 框选助手 看屏助手 悬浮球 语音输入 操作教学","sight"),
    "agenda": ("提醒与自动任务","定时任务 提醒我 文件夹监听 条件触发 到期提醒","proactive"),
    "timeline": ("时间线与记忆建议","记忆冲突 记忆关联 个人画像 任务时间线","proactive"),
}


def open_desk(owner,host,key,goal=""):
    module = importlib.import_module("."+TOOLS[key][2],__name__)
    return module.open_panel(owner,host,key,goal)


def requested(text):
    if text.lstrip().startswith("/"):
        return
    for key,(name,tags,_) in TOOLS.items():
        if any(keyword in text for keyword in [name,*tags.split()]):
            return key
