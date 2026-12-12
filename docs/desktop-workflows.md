# 桌面功能启动与逐模块验收

进入仓库，在已连接的 Windows x64 桌面上启动 `python -m src.game_capture_app`。依赖、绑定快捷键及模型凭据见 [游戏助手启动说明](game-assistant-design.md)。主窗口和游戏对话的「工具」菜单均提供下列操作。各模块可以分别运行和验证。需要操作公开网页时，安装 [独立网页操作工具](browser-tool.md)。

| 模块 | 真机验收路径 | 条件 |
| --- | --- | --- |
| [通用任务中心](assistant.md) | 临时目录内查找、备份、恢复、撤回，重开历史核对状态和偏好候选。 | 安装 requirements-assistant.txt。手动计划可离线使用。 |
| 游戏性能调优 | 绑定进程，录入或提取图形设置，确认菜单覆盖。采基线、让助手给一项建议，手动调整后填实际值，回同一场景复测。选保留、恢复或重测，再重开查看会话。 | 官方 PresentMon 2.6.1 x64 CLI。模型用于建议和截图提取。NVIDIA 配置可跳过。LibreHardwareMonitor WMI 可用时读一份同期温度、频率、功耗和负载。 |
| 冷门游戏建册 | 在工具中登记游戏，或在未识别的对话里提到公开游戏名并确认登记。用类型手册先答，允许在后台研究。建册后下一轮读取新手册。 | 设置 Brave Search、审核和研究模型。可填公开版本、区服。经确认可绑定已打开的窗口，将进程名和完整路径只存在本机。 |
| 全队 DPS | 选原神或鸣潮，选至多四张截图或直接填入实测数据。确认伤害段数及循环秒数后查看全队、各角色及每项输出。 | 截图提取用视觉端点。手填数据可以离线算。 |
| [批量 MOD 助手](mod-batch.md) | 选择游戏目录，选择多个 ZIP 或固定项目版本，预览、应用并检查文件。可按部署记录回退。 | 已支持的目录布局和框架，详见模块文档。 |
| [Minecraft MOD 助手](mod-agent.md) | 选择 Prism 原实例，预览新增与前置，在新副本测试，复查日志并按需归档。 | Java 版 Fabric，Modrinth。按项目 ID 直接预览无需模型。 |
| 文件助手 | 选授权目录，输入要找或整理的自然语言要求。可启用长期记忆。定位和打开先核验候选，整理先在三视图草稿检查，点击确认才移动文件。 | 文本模型。启用长期记忆时另需向量端点。测试整理请先选临时目录。 |
| [磁盘空间助手](disk-space.md) | 选择授权范围，查看分类和增长。对临时样本预览暂存、重开后恢复，按需迁出大文件。 | 本机分析无需模型。重复包核验和记忆保护按需开启。AI 建议需聊天端点。 |
| [软件安装与管理](software.md) | 扫描本机清单，搜索公开包，核对 ID 和版本后预览。取消或确认单项操作，重扫查看历史。 | 清单使用 Windows 注册表。包管理需要 WinGet。AI 建议可选。 |
| [电脑故障诊断](diagnostics.md) | 选择软件、网络、设备或综合排查，核对线索。手动尝试调整后按原范围复查，可保存诊断记忆。 | Windows PowerShell 和现有桌面依赖。联网测试、AI 解读、记忆写入分别授权。 |
| [Windows 系统设置助手](windows-settings.md) | 输入需求或选择设置。读取当前值，预览并确认电源调整，再从记录恢复。启动项、浏览器、通知和多屏等在系统页确认。 | Windows 桌面。模型分析与选定启动项名称发送均可选。 |
| [桌面操作助手](desktop-operator.md) | 倒计时绑定窗口，本机查看控件，预览下一步。单步或逐项审查执行，按 F8 停止。 | Windows x64、comtypes。模型用于决策，单窗口截图另行授权。 |
| 内存整理 | 在对话里输入「把内存清理改成全量」或打开参数工具。确认后只写配置。打开只读恢复手册，把参数切回普通模式，再用「一键内存整理」启动。 | 官方 Mem Reduct 3.5.2 x64 的 `memreduct.exe` 放到 `scripts`。管理员提示和实际清理由工具处理。 |

[游戏资讯与计算器来源手册](game-knowledge/source-handbook.md) 已接入游戏对话。公开信息联查使用既有搜索及浏览器配置。

## 冷门游戏的外部服务配置

- `ICT_BRAVE_SEARCH_KEY` 指向 Brave Search 的订阅凭据。[Brave Web Search](https://api-dashboard.search.brave.com/documentation/services/web-search)
- `ICT_SEARCH_AUDIT_BASE_URL`、`ICT_SEARCH_AUDIT_MODEL`、`ICT_SEARCH_AUDIT_API_KEY` 为独立审核调用。
- `ICT_RESEARCH_BASE_URL`、`ICT_RESEARCH_MODEL`、`ICT_RESEARCH_API_KEY` 为新手册研究调用。
- 建册请求只包含公开游戏元数据。查询和最终提交是研究实例的两个动作。只有审核放行的资料才给研究实例。失败保留类型手册，菜单可重试；已有手册保留。

## DPS 的结果口径

计算器接受每段实测伤害，或用户确认的「面板属性 × 技能倍率 + 额外基础伤害」，再应用增伤、防御、抗性和其他已确认的乘数。要计算暴击期望，必须同时给出暴击率和额外暴击伤害，并以未暴击伤害输入。程序将各段乘以命中段数与同伤害目标数，再除以全队循环时长。装备被动、反应、增益覆盖和敌人机制需要实际观测或确认相应乘数。本版没有角色、武器和装备的全版本数值库，也不会从单张角色面板猜出完整循环。[原神伤害公式参考](https://library.keqingmains.com/combat-mechanics/damage/damage-formula) · [鸣潮计算器参考](https://www.wutheringtools.com/)

## 本机或模拟测试

```powershell
python -m unittest discover -s tests -p test_desktop_workflows.py
python -m unittest discover -s tests
```

性能、DPS、文件、内存参数和建册核心均可独立调用。前一条命令使用模拟采样、模拟模型和临时 SQLite，无需输入凭据。测试 Windows 原生采集、文件 Shell 行为和外部服务时，分别运行对应入口并记录 Windows 版本、目标游戏和失败提示。华为云发布操作另见 [AgentArts 接入](agentarts.md)。
