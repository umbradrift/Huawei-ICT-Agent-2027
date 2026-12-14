"""Adapters to the existing read-only services and interactive specialists."""
from .catalog import Catalog, Tool, Output
from ..everyday.checkup import checkup
from ..system_tools import TOOLS as SYSTEM_TOOLS
from .. import desk
from ..companion import AGENT, GAMES
from ..study import TOOLS as STUDY_TOOLS
from .. import computer_agent, windows_settings
from ..file_agent import FileAgent
from ..game_manuals import read_graphics_manual
from ..disk_space import root_path
from ..settings_workflow import power_text, startup_text


def combined(key):
    def run(ctx):
        result = computer_agent.run("单项检查", [key], data=ctx.data, reader=ctx.reader,
                                    root=ctx.root, log=ctx.log, binding=ctx.binding, cancel=ctx.cancel)
        ctx.check()
        usable = [r for r in result.rows if r.available]
        return Output("\n".join(r.fact for r in usable) or "缺少有效记录，请进入专项助手补采。",
                      result.render(), {"available": len(usable),
                                        "attention": sum(r.status == "需核对" for r in usable)},
                      status="ok" if usable else "missing")
    return run


def find(ctx, keyword):
    agent = FileAgent({"chosen": root_path(ctx.root)})
    result = agent.search_files("chosen", keyword, limit=20)
    count = result["total_matches"]
    return Output(f"找到 {count} 个文件，" + ("部分目录未查完。" if result["partial"] else "位置仅在本机显示。"),
                  "\n".join(f["path"] for f in result["files"]), {"count": count, "partial": result["partial"]},
                  candidates=tuple((path, identity) for _, path, identity in agent.candidates.values()))


def settings(ctx, topic):
    if topic == "power":
        local = power_text(windows_settings.NativePower())
    elif topic == "startup":
        local = startup_text(windows_settings.startup())
    elif topic == "browser":
        local = str(windows_settings.browsers())
    else:
        local = str(windows_settings.monitors())
    return Output("设置详情已在本机显示。", local)


def trial(ctx):
    session = ctx.log.latest(*ctx.binding) if ctx.log and ctx.binding else None
    if not session:
        return Output("当前绑定进程没有调优会话。", status="missing")
    events = ctx.log.events(session)
    latest = events[-1]
    info = {"phase": latest["phase"], "round": latest["round"], "settings": len(latest["settings"])}
    local = "\n".join(f"{k} = {v}" for k,v in latest["settings"].items())
    sample = next((e for e in reversed(events) if e["event"] in {
        "retest", "baseline", "sample_error", "sample_unavailable"}), None)
    if not sample or sample["event"] in ("sample_error", "sample_unavailable"):
        return Output("已记录设置，缺少最近一次有效采样。", local, info, status="missing")
    report = sample["last_report"]
    info.update(sample=sample["event"], p99_ms=report["p99_ms"], target_fps=report["target_fps"],
                long_frames_per_min=report["long_frames_per_min"], sampled_at=sample["utc"])
    text = [f"最近采样 P99 {report['p99_ms']:.2f} ms，每分钟长帧 {report['long_frames_per_min']:.1f} 次。",
            *report.get("observations", [])]
    if sample["event"] == "retest":
        comparison = sample["comparison"]
        verdict = comparison["status"]
        info.update(verdict=verdict, compared_round=sample["round"])
        local += f"\n第 {sample['round']} 轮试调 {sample['proposal']['name']} → {sample['actual']}"
        if verdict == "incomparable":
            text.append("前后条件不可比，不能判断改善。")
        else:
            delta = comparison["p99_change_percent"]
            info.update(p99_change_percent=delta, long_frame_delta=comparison["long_frames_per_min_change"])
            text.append(f"第 {sample['round']} 轮 P99 变化 {delta:+.2f}%，仅代表本次复测。")
    if latest["phase"] == "retest":
        text.append("仍在等待下一次复测，以上为此前数据。")
    return Output("\n".join(text), local, info)


def graphics(ctx, topic):
    section = read_graphics_manual([topic])["sections"][topic]
    return Output(section["title"] + "\n" + section["body"][:650], section["body"])


# Each id corresponds to a concrete, already reviewed UI entry point in CaptureApp.
PANELS = {
    **{key: ("work", name, aliases) for key, (name, aliases, _) in desk.TOOLS.items()},
    **{key: ("work", name, aliases) for key, (name, aliases) in AGENT.items()},
    **{key: ("game", name, aliases) for key, (name, aliases) in GAMES.items()},
    **{key: ("system", name, aliases) for key, (name, aliases) in SYSTEM_TOOLS.items()},
    **{key: ("work", name, aliases) for key, (name, aliases) in STUDY_TOOLS.items()},
    "file_manager": ("files", "整理文件与版本对比", "桌面整理 分类 重命名 移动 搜正文 查重 撤销"),
    "disk_manager": ("files", "磁盘清理与迁出", "空间 清理 缓存 C盘 腾出"),
    "install": ("apps", "软件安装更新与卸载", "安装软件 winget 升级 软件管理 卸载 运行库 安装路径"),
    "repair": ("system", "软件故障修复与恢复", "故障修复 重置配置 软件打不开 闪退"),
    "residue": ("apps", "检查卸载残留", "卸载残留 缓存 暂存 清理残留"),
    "recover": ("files", "找回误删或未保存文件", "文件找回 自动保存 回收站 恢复误删 备份"),
    "queue": ("files", "下载队列与续传", "批量下载 暂停下载 断点续传 下载管理"),
    "peripherals": ("system", "外设与打印队列", "外设 打印机 蓝牙 键盘 鼠标 摄像头 设备配对"),
    "screens": ("apps", "多显示器与窗口布局", "分辨率 刷新率 主屏 副屏 双屏 多显示器 缩放"),
    "audio": ("system", "应用音量与麦克风测试", "耳机 声音 音频 混音器 音量 麦克风 没声音"),
    "settings": ("system", "修改 Windows 设置", "合盖 睡眠 熄屏 开机启动 蓝牙 声音 免打扰"),
    "diagnose": ("system", "专项故障复查", "闪退 崩溃 无法启动 诊断 网络 故障"),
    "operate": ("work", "软件使用引导与单窗口操作", "操作窗口 点击 控件 截屏 操作经验 界面 软件教程 怎么用"),
    "browser": ("work", "网页操作与摘录", "网页 查网站 浏览器 翻页 搜索"),
    "tune": ("game", "采集与调优游戏性能", "游戏卡顿 掉帧 低帧 优化 复测 帧率"),
    "mods": ("game", "跨游戏 MOD 管理", "模组 装mod 批量安装 前置 依赖 回滚"),
    "prism": ("game", "Minecraft 模组副本", "minecraft 我的世界 prism fabric 整合包"),
    "dps": ("game", "全队 DPS 计算", "原神 鸣潮 循环 伤害"),
    "game_chat": ("game", "游戏问答和截图分析", "游戏手册 游戏机制 截图提问 攻略 冷门游戏"),
    "cleanup": ("system", "内存清理参数", "清理内存 memreduct 内存整理 普通 全量"),
    "joint": ("system", "联合排查报告", "联合排查 综合检查"),
    "memories": ("work", "管理记忆和操作经验", "记忆 偏好 冲突 修正 历史"),
}


def build():
    catalog = Catalog()
    catalog.add(Tool("checkup", "system", "电脑综合体检", "整机体检 电脑体检 健康报告 启动项 负载",
                     "read", "none", "异常线索、缺失项目和指标变化",
                     help="仅本机读取，保留最近 20 次数值指标用于对比。"), checkup)
    for key, group, title, aliases in [
        ("health", "system", "系统健康检查", "电脑卡顿 系统负载 崩溃 闪退 故障"),
        ("space", "files", "目录与磁盘占用统计", "空间不够 C盘 盘满 大文件 空间 占用 快满"),
        ("software", "apps", "最近七天软件变化", "软件变更 最近安装 最近更新 最近升级"),
        ("performance", "game", "当前游戏的帧时间历史", "掉帧 低帧 卡顿 fps 性能 游戏卡 p99"),
    ]:
        catalog.add(Tool(key, group, title, aliases, "read", "folder" if key == "space" else "none",
                         computer_agent.TOOLS[key], help="仅返回已取得的线索，缺少样本需另行采集。"), combined(key))
    catalog.add(Tool("trial", "game", "核对游戏设置与调优复测", "复测 低帧 试调 比较 画质 游戏设置",
                     "read", "none", "采样、硬件负载线索和同场景复测变化",
                     help="仅查看绑定进程的最近一次调优记录。具体设置值只在本机展示。"), trial)
    catalog.add(Tool("find", "files", "按名称查找文件", "找文件 找回 搜文件 实验报告 查找",
                     "read", "folder", "匹配数量，路径留在本机", {"keyword": "文件名片段"}), find)
    catalog.add(Tool("inspect_settings", "system", "读取系统设置", "显示器 默认浏览器 电源 启动项 分屏",
                     "read", "none", "设置详情仅本机可见",
                     {"topic": ("power", "startup", "browser", "monitors")}), settings)
    catalog.add(Tool("graphics", "game", "查图形设置手册", "显卡 画质 分辨率 光追 超分 抗锯齿 延迟",
                     "read", "none", "指定章节摘要", {"topic": tuple(read_graphics_manual()["catalog"])}), graphics)
    for key, (group, title, aliases) in PANELS.items():
        catalog.add(Tool(key, group, title, aliases, "panel", "none", "由用户核对专项结果",
                         help="只打开对应入口。实际变更、模型请求和联网按原面板逐项授权。"),
                    lambda host, owner, goal, name=key: host.open_task_panel(owner, name, goal))
    from . import documents, transfer, machine, exchange, workflow
    from ..desk import delivery
    for module in (documents, transfer, machine, delivery, exchange, workflow):
        module.register(catalog)
    from ..companion.workflows import bundle
    catalog.add(Tool("word_bundle", "work", "检索资料并生成 Word 摘录", "报告 作业截止 记忆草稿",
                     "create", "convert", "Word、待办候选和记忆草稿", {"keyword":"关键词"},
                     "最多 60 份共 32 MiB 文档，跳过其他类型。草稿需另行核对。"), bundle)
    return catalog
