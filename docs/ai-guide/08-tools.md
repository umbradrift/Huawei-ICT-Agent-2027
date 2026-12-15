# 用工具 ID 定位实现（149 项）

[返回 AI 入口](README.md) · [查参数、输入范围和限制](../submission/catalog.md)

定位按钮时，用页面查找搜索中文标题或英文 ID。这里列的是实现落点，参数和权限看工具目录。表格根据 c38d802 的 build() 返回值、处理函数和 CaptureApp.open_task_panel 的分派生成。工作台快捷面板还经 desk.TOOLS 动态导入。

- 对普通工具，按右列查函数。多个工具可以共用同一函数，在函数里再按 ID 分支。
- 对“转交专项助手”，右列是接收界面。真正的业务动作要追按钮回调。打开窗口不等于执行成功。
- “输入类型”是 Tool.source 的字符串。计划中的 step.source 是整数编号。两者不可交换。

## 只读（25）

| 工具 ID | 中文名称 | 输入类型 | 文件和符号 |
|---|---|---|---|
| `checkup` | 电脑综合体检 | `none` | [`src/everyday/checkup.py · checkup`](../../src/everyday/checkup.py#L13) |
| `clipboard` | 整理剪贴板文本 | `clip` | [`src/assistant/machine.py · clipboard`](../../src/assistant/machine.py#L277) |
| `compare_inventory` | 对比换机清单 | `files` | [`src/assistant/transfer.py · compare_inventory`](../../src/assistant/transfer.py#L101) |
| `dated_find` | 按时间查找候选 | `folder` | [`src/desk/delivery.py · dated_find`](../../src/desk/delivery.py#L20) |
| `developer` | 开发环境自检 | `none` | [`src/assistant/machine.py · developer`](../../src/assistant/machine.py#L230) |
| `devices` | 外设异常检查 | `none` | [`src/assistant/machine.py · devices`](../../src/assistant/machine.py#L194) |
| `doc_stats` | 统计字数 | `files` | [`src/assistant/exchange.py · run`](../../src/assistant/exchange.py#L332) |
| `find` | 按名称查找文件 | `folder` | [`src/assistant/builtin.py · find`](../../src/assistant/builtin.py#L28) |
| `graphics` | 查图形设置手册 | `none` | [`src/assistant/builtin.py · graphics`](../../src/assistant/builtin.py#L82) |
| `hardware` | 识别处理器、显卡和内存 | `none` | [`src/assistant/machine.py · hardware`](../../src/assistant/machine.py#L150) |
| `health` | 系统健康检查 | `none` | [`src/assistant/builtin.py · combined`](../../src/assistant/builtin.py#L15) |
| `inspect_settings` | 读取系统设置 | `none` | [`src/assistant/builtin.py · settings`](../../src/assistant/builtin.py#L37) |
| `installer` | 检查安装包身份 | `files` | [`src/assistant/machine.py · installer`](../../src/assistant/machine.py#L249) |
| `locate_game` | 定位游戏存档或配置 | `folder` | [`src/assistant/transfer.py · locate_game`](../../src/assistant/transfer.py#L119) |
| `notifications` | 汇总粘贴的通知 | `notifications` | [`src/assistant/machine.py · notifications`](../../src/assistant/machine.py#L288) |
| `ocr` | 截图和图片文字识别 | `screen` | [`src/assistant/documents.py · ocr`](../../src/assistant/documents.py#L100) |
| `pdf_audit` | 检查PDF页面 | `files` | [`src/assistant/exchange.py · run`](../../src/assistant/exchange.py#L332) |
| `performance` | 当前游戏的帧时间历史 | `none` | [`src/assistant/builtin.py · combined`](../../src/assistant/builtin.py#L15) |
| `processes` | 后台进程资源排行 | `none` | [`src/assistant/machine.py · processes`](../../src/assistant/machine.py#L159) |
| `same_files` | 检查重复文件 | `files` | [`src/assistant/exchange.py · run`](../../src/assistant/exchange.py#L332) |
| `sheet_audit` | 表格体检 | `files` | [`src/assistant/exchange.py · run`](../../src/assistant/exchange.py#L332) |
| `software` | 最近七天软件变化 | `none` | [`src/assistant/builtin.py · combined`](../../src/assistant/builtin.py#L15) |
| `space` | 目录与磁盘占用统计 | `folder` | [`src/assistant/builtin.py · combined`](../../src/assistant/builtin.py#L15) |
| `trial` | 核对游戏设置与调优复测 | `none` | [`src/assistant/builtin.py · trial`](../../src/assistant/builtin.py#L49) |
| `versions_diff` | 比较文档正文 | `files` | [`src/desk/delivery.py · versions`](../../src/desk/delivery.py#L40) |

## 生成新副本（38）

| 工具 ID | 中文名称 | 输入类型 | 文件和符号 |
|---|---|---|---|
| `archives` | 批量打包解压 ZIP | `convert` | [`src/assistant/transfer.py · archives`](../../src/assistant/transfer.py#L36) |
| `backup` | 文件版本备份 | `convert` | [`src/assistant/transfer.py · snapshot`](../../src/assistant/transfer.py#L60) |
| `checked_zip` | 核对材料并生成 ZIP | `convert` | [`src/desk/delivery.py · checked_zip`](../../src/desk/delivery.py#L147) |
| `compact_pdf` | 正文转限体积 PDF | `convert` | [`src/desk/delivery.py · compact_pdf`](../../src/desk/delivery.py#L108) |
| `cross_check` | 多源核对 | `convert` | [`src/assistant/exchange.py · run`](../../src/assistant/exchange.py#L332) |
| `cross_tables` | 三表预核对 | `convert` | [`src/assistant/exchange.py · run`](../../src/assistant/exchange.py#L332) |
| `doc_outline` | 提取文档大纲 | `convert` | [`src/assistant/exchange.py · run`](../../src/assistant/exchange.py#L332) |
| `doc_terms` | 统计术语 | `convert` | [`src/assistant/exchange.py · run`](../../src/assistant/exchange.py#L332) |
| `documents` | 文档转文本或合并 PDF | `convert` | [`src/assistant/documents.py · documents`](../../src/assistant/documents.py#L36) |
| `fit_copy` | 生成限体积副本 | `convert` | [`src/desk/delivery.py · fit_copy`](../../src/desk/delivery.py#L120) |
| `game_config` | 生成游戏配置对照副本 | `convert` | [`src/assistant/transfer.py · game_config`](../../src/assistant/transfer.py#L135) |
| `images` | 批量图片转换与压缩 | `convert` | [`src/assistant/documents.py · images`](../../src/assistant/documents.py#L74) |
| `key_align` | 按键对齐 | `convert` | [`src/assistant/exchange.py · run`](../../src/assistant/exchange.py#L332) |
| `manifest` | 生成校验清单 | `convert` | [`src/assistant/exchange.py · run`](../../src/assistant/exchange.py#L332) |
| `media` | 音视频转码及字幕提取 | `convert` | [`src/assistant/documents.py · transcode`](../../src/assistant/documents.py#L114) |
| `migration` | 导出换机软件清单 | `output` | [`src/assistant/transfer.py · migrate`](../../src/assistant/transfer.py#L93) |
| `named_copy` | 按指定名称创建副本 | `convert` | [`src/desk/delivery.py · named_copy`](../../src/desk/delivery.py#L141) |
| `page_fields` | 网页表单清单 | `convert` | [`src/assistant/exchange.py · run`](../../src/assistant/exchange.py#L332) |
| `page_links` | 整理网页链接 | `convert` | [`src/assistant/exchange.py · run`](../../src/assistant/exchange.py#L332) |
| `page_tables` | 提取网页表格 | `convert` | [`src/assistant/exchange.py · run`](../../src/assistant/exchange.py#L332) |
| `page_text` | 提取网页正文 | `convert` | [`src/assistant/exchange.py · run`](../../src/assistant/exchange.py#L332) |
| `pdf_rotate` | 顺时针旋转PDF | `convert` | [`src/assistant/exchange.py · run`](../../src/assistant/exchange.py#L332) |
| `pdf_split` | 逐页拆分PDF | `convert` | [`src/assistant/exchange.py · run`](../../src/assistant/exchange.py#L332) |
| `photo_clean` | 清除图片元数据 | `convert` | [`src/assistant/exchange.py · run`](../../src/assistant/exchange.py#L332) |
| `photo_grid` | 制作照片索引 | `convert` | [`src/assistant/exchange.py · run`](../../src/assistant/exchange.py#L332) |
| `report_pdf` | 正文转 PDF | `convert` | [`src/desk/delivery.py · report_pdf`](../../src/desk/delivery.py#L101) |
| `restore` | 从备份恢复副本 | `restore` | [`src/assistant/transfer.py · restore`](../../src/assistant/transfer.py#L69) |
| `saves` | 游戏存档备份 | `convert` | [`src/assistant/transfer.py · snapshot`](../../src/assistant/transfer.py#L60) |
| `sheet_clean` | 清洗表格 | `convert` | [`src/assistant/exchange.py · run`](../../src/assistant/exchange.py#L332) |
| `sheet_diff` | 对比表格 | `convert` | [`src/assistant/exchange.py · run`](../../src/assistant/exchange.py#L332) |
| `sheet_join` | 合并表格 | `convert` | [`src/assistant/exchange.py · run`](../../src/assistant/exchange.py#L332) |
| `sheet_summary` | 分组汇总 | `convert` | [`src/assistant/exchange.py · run`](../../src/assistant/exchange.py#L332) |
| `slides_build` | 生成演示文稿 | `convert` | [`src/assistant/exchange.py · run`](../../src/assistant/exchange.py#L332) |
| `slides_notes` | 提取讲稿 | `convert` | [`src/assistant/exchange.py · run`](../../src/assistant/exchange.py#L332) |
| `slides_style` | 统一幻灯片样式 | `convert` | [`src/assistant/exchange.py · run`](../../src/assistant/exchange.py#L332) |
| `todo_extract` | 提取待办 | `convert` | [`src/assistant/exchange.py · run`](../../src/assistant/exchange.py#L332) |
| `word_bundle` | 检索资料并生成 Word 摘录 | `convert` | [`src/companion/workflows.py · bundle`](../../src/companion/workflows.py#L13) |
| `word_layout` | 报告自动排版 | `convert` | [`src/assistant/exchange.py · run`](../../src/assistant/exchange.py#L332) |

## 转交专项助手（78）

| 工具 ID | 中文名称 | 输入类型 | 文件和符号 |
|---|---|---|---|
| `acceptance` | 自主任务验收 | `none` | [`src/companion/agent_panel.py · AgentPanel`](../../src/companion/agent_panel.py#L12) |
| `agenda` | 提醒与自动任务 | `none` | [`src/desk/proactive.py · open_panel`](../../src/desk/proactive.py#L253) |
| `app_lab` | 项目环境与场景配置 | `none` | [`src/desk/system_lab.py · open_panel`](../../src/desk/system_lab.py#L148) |
| `archive_desk` | 跨目录资料与版本 | `none` | [`src/desk/hub.py · open_panel`](../../src/desk/hub.py#L327) |
| `associations` | 默认应用管理 | `none` | [`src/system_tools/panel.py · SystemPanel`](../../src/system_tools/panel.py#L38) |
| `audio` | 应用音量与麦克风测试 | `none` | [`src/everyday/panels.py · DevicePanel`](../../src/everyday/panels.py#L435) |
| `batch` | 批量格式转换 | `none` | [`src/study/panel.py · StudyPanel`](../../src/study/panel.py#L41) |
| `battery` | 电源与续航 | `none` | [`src/system_tools/panel.py · SystemPanel`](../../src/system_tools/panel.py#L38) |
| `boot` | 开机启动管理 | `none` | [`src/system_tools/panel.py · SystemPanel`](../../src/system_tools/panel.py#L38) |
| `browser` | 网页操作与摘录 | `none` | [`src/browser_panel.py · open_browser_task`](../../src/browser_panel.py#L38) |
| `calendar` | 日程与消息 | `none` | [`src/desk/hub.py · open_panel`](../../src/desk/hub.py#L327) |
| `checkpoint` | 恢复工作现场 | `none` | [`src/desk/hub.py · open_panel`](../../src/desk/hub.py#L327) |
| `cleanup` | 内存清理参数 | `none` | [`src/cleanup_panel.py · CleanupPanel`](../../src/cleanup_panel.py#L10) |
| `clip_lab` | 剪贴板与截图文字 | `none` | [`src/desk/daily.py · open_panel`](../../src/desk/daily.py#L148) |
| `compose` | 跨应用任务编排 | `none` | [`src/companion/agent_panel.py · AgentPanel`](../../src/companion/agent_panel.py#L12) |
| `courses` | 课程与作业管理 | `none` | [`src/study/panel.py · StudyPanel`](../../src/study/panel.py#L41) |
| `daily_lab` | 图片与文件加工 | `none` | [`src/desk/daily.py · open_panel`](../../src/desk/daily.py#L148) |
| `demonstrate` | 示范一次学会操作 | `none` | [`src/companion/agent_panel.py · AgentPanel`](../../src/companion/agent_panel.py#L12) |
| `diagnose` | 专项故障复查 | `none` | [`src/diagnostic_panel.py · DiagnosticPanel`](../../src/diagnostic_panel.py#L19) |
| `disk_manager` | 磁盘清理与迁出 | `none` | [`src/disk_panel.py · DiskPanel`](../../src/disk_panel.py#L49) |
| `dps` | 全队 DPS 计算 | `none` | [`src/dps_panel.py · open_dps`](../../src/dps_panel.py#L32) |
| `drivers` | 驱动管理 | `none` | [`src/system_tools/panel.py · SystemPanel`](../../src/system_tools/panel.py#L38) |
| `excel` | Excel 清洗与分析 | `none` | [`src/study/panel.py · StudyPanel`](../../src/study/panel.py#L41) |
| `file_manager` | 整理文件与版本对比 | `none` | [`src/file_task_panel.py · open_file_task`](../../src/file_task_panel.py#L120) |
| `game_chat` | 游戏问答和截图分析 | `none` | [`src/game_capture_app.py · CaptureApp`](../../src/game_capture_app.py#L76) |
| `game_clip` | 游戏录像助手 | `none` | [`src/companion/game_panel.py · GamePanel`](../../src/companion/game_panel.py#L17) |
| `game_crash` | 游戏崩溃分析 | `none` | [`src/companion/game_panel.py · GamePanel`](../../src/companion/game_panel.py#L17) |
| `game_fit` | 硬件性能匹配 | `none` | [`src/companion/game_panel.py · GamePanel`](../../src/companion/game_panel.py#L17) |
| `game_move` | 游戏迁移助手 | `none` | [`src/companion/game_panel.py · GamePanel`](../../src/companion/game_panel.py#L17) |
| `game_net` | 游戏网络体验分析 | `none` | [`src/companion/game_panel.py · GamePanel`](../../src/companion/game_panel.py#L17) |
| `game_news` | 游戏知识库维护 | `none` | [`src/companion/game_panel.py · GamePanel`](../../src/companion/game_panel.py#L17) |
| `game_patch` | 游戏更新影响分析 | `none` | [`src/companion/game_panel.py · GamePanel`](../../src/companion/game_panel.py#L17) |
| `game_profile` | 游戏专属配置档案 | `none` | [`src/companion/game_panel.py · GamePanel`](../../src/companion/game_panel.py#L17) |
| `game_read` | 识别游戏配置 | `none` | [`src/companion/game_panel.py · GamePanel`](../../src/companion/game_panel.py#L17) |
| `game_stats` | 游戏数据分析 | `none` | [`src/companion/game_panel.py · GamePanel`](../../src/companion/game_panel.py#L17) |
| `habits` | 用户习惯建模 | `none` | [`src/companion/agent_panel.py · AgentPanel`](../../src/companion/agent_panel.py#L12) |
| `install` | 软件安装更新与卸载 | `none` | [`src/software_panel.py · SoftwarePanel`](../../src/software_panel.py#L14) |
| `joint` | 联合排查报告 | `none` | [`src/computer_panel.py · ComputerPanel`](../../src/computer_panel.py#L14) |
| `learn_app` | 学习陌生软件 | `none` | [`src/companion/agent_panel.py · AgentPanel`](../../src/companion/agent_panel.py#L12) |
| `locks` | 文件占用排查 | `none` | [`src/system_tools/panel.py · SystemPanel`](../../src/system_tools/panel.py#L38) |
| `mail` | 邮件助手 | `none` | [`src/study/panel.py · StudyPanel`](../../src/study/panel.py#L41) |
| `materials` | 智能资料库 | `none` | [`src/study/panel.py · StudyPanel`](../../src/study/panel.py#L41) |
| `meeting` | 会议助手 | `none` | [`src/study/panel.py · StudyPanel`](../../src/study/panel.py#L41) |
| `memories` | 管理记忆和操作经验 | `none` | [`src/assistant/knowledge.py · Knowledge`](../../src/assistant/knowledge.py#L15) |
| `mods` | 跨游戏 MOD 管理 | `none` | [`src/mod_quick_panel.py · QuickPanel`](../../src/mod_quick_panel.py#L21) |
| `operate` | 软件使用引导与单窗口操作 | `none` | [`src/operator_panel.py · OperatorPanel`](../../src/operator_panel.py#L27) |
| `pdf` | PDF 深度处理 | `none` | [`src/study/panel.py · StudyPanel`](../../src/study/panel.py#L41) |
| `peripherals` | 外设与打印队列 | `none` | [`src/everyday/panels.py · DevicePanel`](../../src/everyday/panels.py#L435) |
| `portable` | 换机与随行任务 | `none` | [`src/desk/hub.py · open_panel`](../../src/desk/hub.py#L327) |
| `prism` | Minecraft 模组副本 | `none` | [`src/mod_panel.py · ModPanel`](../../src/mod_panel.py#L56) |
| `project_search` | 近期活动与文件来源 | `none` | [`src/desk/context.py · open_panel`](../../src/desk/context.py#L182) |
| `projects` | 智能工作空间 | `none` | [`src/desk/projects.py · open_panel`](../../src/desk/projects.py#L197) |
| `queue` | 下载队列与续传 | `none` | [`src/everyday/panels.py · QueuePanel`](../../src/everyday/panels.py#L339) |
| `recover` | 找回误删或未保存文件 | `none` | [`src/everyday/panels.py · Finder`](../../src/everyday/panels.py#L264) |
| `repair` | 软件故障修复与恢复 | `none` | [`src/everyday/panels.py · Maintenance`](../../src/everyday/panels.py#L151) |
| `residue` | 检查卸载残留 | `none` | [`src/everyday/panels.py · Maintenance`](../../src/everyday/panels.py#L151) |
| `rollback` | 智能操作撤销中心 | `none` | [`src/companion/agent_panel.py · AgentPanel`](../../src/companion/agent_panel.py#L12) |
| `runtimes` | 系统环境管理 | `none` | [`src/system_tools/panel.py · SystemPanel`](../../src/system_tools/panel.py#L38) |
| `screens` | 多显示器与窗口布局 | `none` | [`src/everyday/panels.py · DevicePanel`](../../src/everyday/panels.py#L435) |
| `settings` | 修改 Windows 设置 | `none` | [`src/settings_panel.py · SettingsPanel`](../../src/settings_panel.py#L20) |
| `sight` | 看屏与指向助手 | `none` | [`src/desk/sight.py · open_panel`](../../src/desk/sight.py#L309) |
| `slides` | PPT 制作与讲稿 | `none` | [`src/study/panel.py · StudyPanel`](../../src/study/panel.py#L41) |
| `snapshot` | 系统状态快照 | `none` | [`src/system_tools/panel.py · SystemPanel`](../../src/system_tools/panel.py#L38) |
| `storage` | 存储设备 | `none` | [`src/system_tools/panel.py · SystemPanel`](../../src/system_tools/panel.py#L38) |
| `studio` | 流程编辑与评测 | `none` | [`src/desk/studio.py · open_panel`](../../src/desk/studio.py#L305) |
| `submit_pack` | 材料检查与打包 | `none` | [`src/desk/daily.py · open_panel`](../../src/desk/daily.py#L148) |
| `system_lab` | 资源趋势与故障复现 | `none` | [`src/desk/system_lab.py · open_panel`](../../src/desk/system_lab.py#L148) |
| `takeover` | 智能求助与人工接管 | `none` | [`src/companion/agent_panel.py · AgentPanel`](../../src/companion/agent_panel.py#L12) |
| `templates` | 智能任务模板 | `none` | [`src/companion/agent_panel.py · AgentPanel`](../../src/companion/agent_panel.py#L12) |
| `thermal` | 温度与散热 | `none` | [`src/system_tools/panel.py · SystemPanel`](../../src/system_tools/panel.py#L38) |
| `timeline` | 时间线与记忆建议 | `none` | [`src/desk/proactive.py · open_panel`](../../src/desk/proactive.py#L253) |
| `tracking` | 电脑使用变化追踪 | `none` | [`src/companion/agent_panel.py · AgentPanel`](../../src/companion/agent_panel.py#L12) |
| `translate` | 双语翻译 | `none` | [`src/study/panel.py · StudyPanel`](../../src/study/panel.py#L41) |
| `tune` | 采集与调优游戏性能 | `none` | [`src/performance_panel.py · PerformancePanel`](../../src/performance_panel.py#L14) |
| `updates` | 系统更新 | `none` | [`src/system_tools/panel.py · SystemPanel`](../../src/system_tools/panel.py#L38) |
| `webdesk` | 网页与表单工作台 | `none` | [`src/desk/hub.py · open_panel`](../../src/desk/hub.py#L327) |
| `word` | Word 排版 | `none` | [`src/study/panel.py · StudyPanel`](../../src/study/panel.py#L41) |
| `workspace` | 窗口布局与恢复 | `none` | [`src/companion/agent_panel.py · AgentPanel`](../../src/companion/agent_panel.py#L12) |

## 联网（4）

| 工具 ID | 中文名称 | 输入类型 | 文件和符号 |
|---|---|---|---|
| `download` | 下载 HTTPS 文件 | `url` | [`src/assistant/transfer.py · download`](../../src/assistant/transfer.py#L202) |
| `network` | 网络连接与重复探测 | `none` | [`src/assistant/machine.py · network`](../../src/assistant/machine.py#L199) |
| `tokyo_homestay` | 东京民宿助手（AgentArts 工作流） | `none` | [`src/assistant/workflow.py · tokyo_homestay`](../../src/assistant/workflow.py#L106) |
| `vision` | 解释屏幕与错误提示 | `vision` | [`src/assistant/documents.py · understand`](../../src/assistant/documents.py#L163) |

## 操作窗口（1）

| 工具 ID | 中文名称 | 输入类型 | 文件和符号 |
|---|---|---|---|
| `window` | 切换或左右排列普通窗口 | `window` | [`src/assistant/machine.py · window`](../../src/assistant/machine.py#L73) |

## 启动程序（3）

| 工具 ID | 中文名称 | 输入类型 | 文件和符号 |
|---|---|---|---|
| `launch` | 打开系统应用 | `none` | [`src/assistant/machine.py · launch`](../../src/assistant/machine.py#L115) |
| `package` | 打开已安装的打包应用 | `app` | [`src/assistant/machine.py · open_package`](../../src/assistant/machine.py#L138) |
| `venv` | 创建 Python 虚拟环境 | `output` | [`src/assistant/machine.py · environment`](../../src/assistant/machine.py#L238) |
