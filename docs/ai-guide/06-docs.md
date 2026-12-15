# 设计、研究和参赛资料（64 个文件）

[返回 AI 入口](README.md) · [工具 ID 反查](08-tools.md)

区分计划、历史记录、当前代码和需要现场证明的内容。若只做初赛交接，先看 submission/START-HERE.md。

## docs

| 文件 | 职责与使用时机 |
|---|---|
| [`docs/action-review.md`](../../docs/action-review.md) | 高风险步骤确认策略和复核场景；对照 action_review 与 review_panel。 |
| [`docs/agentarts-adaptation.md`](../../docs/agentarts-adaptation.md) | 镜像构建、SWR 与运行时适配细节。部分示例属于旧版本，引用配置时先核对日期并脱敏。 |
| [`docs/agentarts-handoff.md`](../../docs/agentarts-handoff.md) | 从桌面演练到云端联调的历史步骤，适合核对部署前后检查项。 |
| [`docs/agentarts.md`](../../docs/agentarts.md) | 早期 SDK 和平台接入技术说明。用 runtime.py 核对现行字段。 |
| [`docs/assistant.md`](../../docs/assistant.md) | 任务中心的交互、责任边界和使用方式。定位 panel.py 与 tasks.py 的产品语义。 |
| [`docs/browser-tool.md`](../../docs/browser-tool.md) | 公开网页操作任务及允许范围。区别于离线 HTML 转换。 |
| [`docs/companion.md`](../../docs/companion.md) | 31–50 批次的游戏及跨任务工作流使用说明。 |
| [`docs/competition.md`](../../docs/competition.md) | 赛题调查、已知条件与待确认事项。本队正式要求另看官方和校内通知。 |
| [`docs/computer-agent.md`](../../docs/computer-agent.md) | 多项只读诊断如何组合，解释联合排查与任务中心的关系。 |
| [`docs/computer-use-research.md`](../../docs/computer-use-research.md) | 早期电脑交互痛点调查，作为选题背景，不能证明功能已经交付。 |
| [`docs/desktop-101-150.md`](../../docs/desktop-101-150.md) | 101–150 批次与项目工作空间介绍。编号代表开发阶段。 |
| [`docs/desktop-151-170.md`](../../docs/desktop-151-170.md) | 151–170 批次中的复合目标、交付及相关限制。 |
| [`docs/desktop-experience.md`](../../docs/desktop-experience.md) | 用户确认操作经验、匹配和删除流程。 |
| [`docs/desktop-general.md`](../../docs/desktop-general.md) | 通用桌面助手的功能与验收说明，查哪些需要真机。 |
| [`docs/desktop-operator.md`](../../docs/desktop-operator.md) | 单窗口 UIA 操作流程、限制和使用前提。 |
| [`docs/desktop-workflows.md`](../../docs/desktop-workflows.md) | 桌面模块启动与分项验收路径，适合准备 Windows 测试。 |
| [`docs/diagnostics.md`](../../docs/diagnostics.md) | 解释故障线索、采样与相同范围复测。 |
| [`docs/disk-space.md`](../../docs/disk-space.md) | 磁盘空间扫描、建议、隔离与恢复的用户操作说明。 |
| [`docs/environment.md`](../../docs/environment.md) | 开发环境工具与检查命令。先核对所在系统和依赖。 |
| [`docs/everyday.md`](../../docs/everyday.md) | 01–10 批次日常能力的使用说明。 |
| [`docs/file-agent-manual.md`](../../docs/file-agent-manual.md) | 文件候选、范围、整理、预览和用户应用边界。查文件任务先读。 |
| [`docs/game-assistant-backlog.md`](../../docs/game-assistant-backlog.md) | 游戏助手待办与阶段计划，不能作为现有功能清单。 |
| [`docs/game-assistant-design.md`](../../docs/game-assistant-design.md) | 游戏截图、悬浮控件和个人记忆的原始设计。 |
| [`docs/game-performance-agent.md`](../../docs/game-performance-agent.md) | 游戏诊断要采哪些证据及怎样解释报告。 |
| [`docs/game-performance-tuning-loop.md`](../../docs/game-performance-tuning-loop.md) | 可复测的单变量调优流程，说明为何需要同场景对照。 |
| [`docs/health-check.json`](../../docs/health-check.json) | 数据型扩展示例 ICT-extension-1，组合硬件、健康与进程检查。它不是运行结果。 |
| [`docs/ideas.md`](../../docs/ideas.md) | 早期选题想法和备选方向，勿据此启动新需求。 |
| [`docs/memory-cleanup-settings.md`](../../docs/memory-cleanup-settings.md) | Windows 内存整理设置恢复说明。安装脚本会带入桌面副本。 |
| [`docs/memory-selection.md`](../../docs/memory-selection.md) | 精简标题、展开候选和命中后回答的设计依据。 |
| [`docs/memory-system-plan.md`](../../docs/memory-system-plan.md) | 长期记忆方案草案，查初衷后以 MemoryStore 和实际测试核实。 |
| [`docs/memory-vector-poc.md`](../../docs/memory-vector-poc.md) | 中文向量查询原型的设置与试验口径，不能外推实际用户命中率。 |
| [`docs/mod-agent.md`](../../docs/mod-agent.md) | Prism 与 Minecraft 模组助手的使用和验收步骤。 |
| [`docs/mod-batch.md`](../../docs/mod-batch.md) | 多游戏模组批量规划、来源、部署与确认边界。 |
| [`docs/progress.md`](../../docs/progress.md) | 按阶段积累的开发记录。按日期与关键字局部读取，遇到环境信息先脱敏，勿整份转载。 |
| [`docs/r2modman-license.md`](../../docs/r2modman-license.md) | 上游布局规则的授权说明，更新规则或分发时核对。 |
| [`docs/requirements.md`](../../docs/requirements.md) | 需求背景与产品约束，区分愿景和当前实现。 |
| [`docs/search-injection-architecture.md`](../../docs/search-injection-architecture.md) | 外部检索材料隔离和审查的设计说明，具体执行看 search_audit。 |
| [`docs/software.md`](../../docs/software.md) | 软件清单、安装管理和能力边界。 |
| [`docs/study.md`](../../docs/study.md) | 11–20 批次的办公与学习工具操作说明。 |
| [`docs/system-tools.md`](../../docs/system-tools.md) | 21–30 批次的系统管理入口及验证方式。 |
| [`docs/windows-optimization-components.md`](../../docs/windows-optimization-components.md) | Windows 性能组件调研清单。清单条目不代表已安装。 |
| [`docs/windows-optimization-research.md`](../../docs/windows-optimization-research.md) | 性能优化方向调研，具体可用操作以代码为准。 |
| [`docs/windows-settings.md`](../../docs/windows-settings.md) | 系统设置读取、预览、应用、核验和恢复步骤。 |
| [`docs/windows-system-interfaces.md`](../../docs/windows-system-interfaces.md) | Windows 系统接口可行性调查，查宿主能力设计依据。 |
| [`docs/workbench.md`](../../docs/workbench.md) | 51–100 批次的智能工作台功能与验收路径。 |
| [`docs/workflow-review.md`](../../docs/workflow-review.md) | 模块工作流程评审，帮助理解为何保留人工确认和交接点。 |

## docs/game-assistant-research

| 文件 | 职责与使用时机 |
|---|---|
| [`docs/game-assistant-research/competitive.md`](../../docs/game-assistant-research/competitive.md) | 竞技、音游、解谜与无障碍等场景需求调研。 |
| [`docs/game-assistant-research/rpg.md`](../../docs/game-assistant-research/rpg.md) | 角色养成、动作 RPG 与合作游戏场景调研。 |
| [`docs/game-assistant-research/screenshots.md`](../../docs/game-assistant-research/screenshots.md) | 截图样例索引，辅助确认截图任务的输入和界面场景。 |
| [`docs/game-assistant-research/strategy.md`](../../docs/game-assistant-research/strategy.md) | 策略、模拟、沙盒等场景的需求与操作调研。 |

## docs/general-agent

| 文件 | 职责与使用时机 |
|---|---|
| [`docs/general-agent/README.md`](../../docs/general-agent/README.md) | 通用能力三轮规划总览，从这里查各阶段目标。 |
| [`docs/general-agent/acceptance.md`](../../docs/general-agent/acceptance.md) | 分项验收、回退与继续开发前需满足的条件。 |
| [`docs/general-agent/backlog.md`](../../docs/general-agent/backlog.md) | 21 个工作包的计划依赖和先后顺序，实际完成情况另查。 |
| [`docs/general-agent/cache.md`](../../docs/general-agent/cache.md) | 上下文、缓存命中和费用设计，结合 meter 与 budget 核对真实实现。 |
| [`docs/general-agent/prefix-study.md`](../../docs/general-agent/prefix-study.md) | 上下文排列的离线比较。共享字节比例不是供应商命中率。 |
| [`docs/general-agent/runtime.md`](../../docs/general-agent/runtime.md) | 跨应用目标如何被拆解、执行和核验的说明。 |
| [`docs/general-agent/status.md`](../../docs/general-agent/status.md) | 通用能力开发记录、指标与局限，按记录日期引用。 |

## docs/submission

| 文件 | 职责与使用时机 |
|---|---|
| [`docs/submission/ICT-Preliminary-Handoff.zip`](../../docs/submission/ICT-Preliminary-Handoff.zip) | 初赛队内交接包，含 21 个条目。与云端规划 ZIP、可安装客户端分开使用。 |
| [`docs/submission/START-HERE.md`](../../docs/submission/START-HERE.md) | 队员填表、录制、复核、提交指导书。需要比赛收尾时优先阅读。 |
| [`docs/submission/README.md`](../../docs/submission/README.md) | 初期项目全景及演示路线。比赛当前镜头和交付安排以 START-HERE 为准。 |
| [`docs/submission/catalog.md`](../../docs/submission/catalog.md) | 从 build() 生成的工具参数与用法表。查某个 ID，避免每轮塞入整张表。 |
| [`docs/submission/gemini.md`](../../docs/submission/gemini.md) | 早期给平台适配者的任务书。保留作历史上下文，不能据此重复搭建或发布。 |
| [`docs/submission/planner-examples.json`](../../docs/submission/planner-examples.json) | 离线合成的 v1、v2 请求和应答样例，随 check_handoff 生成，不是云端日志。 |
| [`docs/submission/verification.md`](../../docs/submission/verification.md) | 较早阶段离线测试范围与未验证项；当前统计需重新执行命令。 |
