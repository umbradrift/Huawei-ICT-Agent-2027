"""Game and cross-task desktop workflows. Registration never captures user data."""
import re

GAMES = {
    "game_read": ("识别游戏配置", "游戏画质配置 读取游戏画质 配置识别"),
    "game_fit": ("硬件性能匹配", "游戏硬件匹配 目标帧率 画质建议"),
    "game_crash": ("游戏崩溃分析", "游戏闪退 崩溃日志 游戏崩溃"),
    "game_move": ("游戏迁移助手", "游戏搬家 迁移游戏 存档备份"),
    "game_patch": ("游戏更新影响分析", "版本影响 游戏更新后 MOD变化"),
    "game_net": ("游戏网络体验分析", "游戏延迟 网络抖动 游戏丢包"),
    "game_clip": ("游戏录像助手", "游戏精彩片段 剪辑录像 高光剪辑"),
    "game_stats": ("游戏数据分析", "比赛复盘 比赛记录 游戏复盘"),
    "game_news": ("游戏知识库维护", "更新游戏知识库 游戏手册过期"),
    "game_profile": ("游戏专属配置档案", "游戏档案 画质档案 调优历史"),
}

AGENT = {
    "demonstrate": ("示范一次学会操作", "教你操作 操作示范 示范录制"),
    "learn_app": ("学习陌生软件", "学习软件 临时手册 软件教程学习"),
    "workspace": ("窗口布局与恢复", "恢复工作环境 工作场景 窗口组合"),
    "compose": ("跨应用任务编排", "串联任务 资料整理流程 跨应用任务"),
    "tracking": ("电脑使用变化追踪", "电脑变化 系统变化追踪 电脑变化追踪"),
    "acceptance": ("自主任务验收", "任务验收 验证任务结果 复核输出"),
    "rollback": ("智能操作撤销中心", "批量撤回 逆序撤回 撤销中心"),
    "habits": ("用户习惯建模", "使用习惯 习惯建议 习惯管理"),
    "templates": ("智能任务模板", "任务模板 保存流程 复用任务"),
    "takeover": ("智能求助与人工接管", "人工接管 接管任务 任务求助"),
}


def requested(text):
    text = re.sub(r"\s+", "", text.strip()[:2000]).lower()
    if text.startswith("/"):
        return None
    for key, (name, aliases) in {**GAMES, **AGENT}.items():
        if any(term.lower() in text for term in [name, *aliases.split()]):
            return key
    if "游戏" in text:
        for pattern, key in (("崩溃|闪退", "crash"), ("迁移|搬家", "move"), ("更新影响", "patch"),
                             ("录像|高光", "clip"), ("网络|延迟|抖动", "net"), ("配置档案", "profile"),
                             ("读取配置|识别配置", "read"), ("知识库", "news")):
            if re.search(pattern, text):
                return "game_"+key
    return None
