"""Desktop menu and task catalog share one registry."""
import importlib

TOOLS = {
    "studio": ("流程编辑与评测","流程编辑器 创建自动化 纠错规则 流程评测 新手模式 离线规划","studio"),
    "system_lab": ("资源趋势与故障复现","资源趋势 后台归因 掉帧对齐 故障复现 网络质量","system_lab"),
    "app_lab": ("项目环境与场景配置","依赖冲突 隔离环境 使用模式 配置迁移","system_lab"),
    "submit_pack": ("材料检查与打包","提交前检查表 材料清单 材料打包 提交材料","daily"),
    "daily_lab": ("图片与文件加工","相似照片 扫描增强 批量改名 智能压缩 编码修复 打印助手","daily"),
    "clip_lab": ("剪贴板与截图文字","剪贴板拼接 截图转表格 截图文字","daily"),
    "projects": ("智能工作空间","继续项目 项目工作空间 智能工作空间 回到项目 项目进度","projects"),
    "project_search": ("近期活动与文件来源","最近下载 安装包在哪 下载的安装包 活动记录 文件来源 关联线索","context"),
    "webdesk": ("网页与表单工作台","多标签摘录 网页表单 表单预填","hub"),
    "archive_desk": ("跨目录资料与版本","文档版本差异 跨目录搜索 图片索引","hub"),
    "calendar": ("日程与消息","日历管理 日程安排 添加日程 整理消息","hub"),
    "portable": ("换机与随行任务","旧机迁移 手机任务单 任务回执","hub"),
    "checkpoint": ("恢复工作现场","接着昨天 继续昨天 保存现场","hub"),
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
