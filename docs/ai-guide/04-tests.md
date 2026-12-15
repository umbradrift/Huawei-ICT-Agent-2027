# 测试与回归（66 个文件）

[返回 AI 入口](README.md) · [工具 ID 反查](08-tools.md)

在根目录用 python -m unittest discover -s tests -p "test_exchange.py" -v 单跑一份文件。数量为静态 test_ 方法定义数，跳过与实际执行结果以测试输出为准。

## 测试文件 A–D

| 文件 | 职责与使用时机 | 定义数与部分导入 |
|---|---|---|
| [`tests/test_action_review.py`](../../tests/test_action_review.py) | 动作文本的风险信号、明确同意、拒绝与重复确认。 | 7 个方法。直接引用 [`action_review`](../../src/action_review.py)、[`file_desktop_task`](../../src/file_desktop_task.py)、[`folder_draft`](../../src/folder_draft.py) |
| [`tests/test_adaptive.py`](../../tests/test_adaptive.py) | 多路合并、替换、延期、撤回和仅修复受损分支。局部恢复问题优先读。 | 9 个方法。直接引用 [`approval`](../../src/assistant/approval.py)、[`builtin`](../../src/assistant/builtin.py)、[`catalog`](../../src/assistant/catalog.py) |
| [`tests/test_agentarts_workflow.py`](../../tests/test_agentarts_workflow.py) | 独立低代码工作流的配置校验、请求样式和响应文本提取。 | 4 个方法。直接引用 [`builtin`](../../src/assistant/builtin.py)、[`runtime`](../../src/assistant/runtime.py)、[`workflow`](../../src/assistant/workflow.py) |
| [`tests/test_assistant_files.py`](../../tests/test_assistant_files.py) | 查找、备份、恢复、来源变化、重开任务和撤回副本。 | 10 个方法。直接引用 [`builtin`](../../src/assistant/builtin.py)、[`catalog`](../../src/assistant/catalog.py)、[`outputs`](../../src/assistant/outputs.py) |
| [`tests/test_assistant_machine.py`](../../tests/test_assistant_machine.py) | 主机适配、环境检查、剪贴板与通知隐私。 | 7 个方法。直接引用 [`builtin`](../../src/assistant/builtin.py)、[`catalog`](../../src/assistant/catalog.py)、[`exchange`](../../src/assistant/exchange.py) |
| [`tests/test_assistant_media.py`](../../tests/test_assistant_media.py) | Office 文档提取、PDF 合并等媒体工具的输入输出。 | 6 个方法。直接引用 [`builtin`](../../src/assistant/builtin.py)、[`catalog`](../../src/assistant/catalog.py)、[`outputs`](../../src/assistant/outputs.py) |
| [`tests/test_assistant_memory.py`](../../tests/test_assistant_memory.py) | 记忆数据库迁移、向量空间、知识类型、冲突及合并原子性。 | 8 个方法。直接引用 [`builtin`](../../src/assistant/builtin.py)、[`catalog`](../../src/assistant/catalog.py)、[`tasks`](../../src/assistant/tasks.py) |
| [`tests/test_assistant_runtime.py`](../../tests/test_assistant_runtime.py) | AgentArts 传输、v2 摘要限制、响应复核与可选 SDK 进程内测试。 | 8 个方法。直接引用 [`catalog`](../../src/assistant/catalog.py)、[`runtime`](../../src/assistant/runtime.py)、[`tasks`](../../src/assistant/tasks.py) |
| [`tests/test_assistant_tasks.py`](../../tests/test_assistant_tasks.py) | 任务主状态、授权失效、窗口交接、错误处理和重开。 | 20 个方法。直接引用 [`approval`](../../src/assistant/approval.py)、[`budget`](../../src/assistant/budget.py)、[`builtin`](../../src/assistant/builtin.py) |
| [`tests/test_awareness.py`](../../tests/test_awareness.py) | 观察范围、项目采样与变化比较。 | 3 个方法。直接引用 [`awareness`](../../src/desk/awareness.py) |
| [`tests/test_brief.py`](../../tests/test_brief.py) | 待办总览、安静状态、延后提醒与建议控制。 | 4 个方法。直接引用 [`builtin`](../../src/assistant/builtin.py)、[`records`](../../src/companion/records.py)、[`brief`](../../src/desk/brief.py) |
| [`tests/test_browser_task.py`](../../tests/test_browser_task.py) | 允许的网页范围、导航、页面变化后重新确认和可选 Chromium 验证。 | 10 个方法。直接引用 [`browser_task`](../../src/browser_task.py)、[`playwright_browser`](../../src/playwright_browser.py)、[`search_audit`](../../src/search_audit.py) |
| [`tests/test_companion_agent.py`](../../tests/test_companion_agent.py) | 协作面板初始化、学习步骤、工作区和记录复用。 | 13 个方法。直接引用 [`builtin`](../../src/assistant/builtin.py)、[`catalog`](../../src/assistant/catalog.py)、[`machine`](../../src/assistant/machine.py) |
| [`tests/test_computer_agent.py`](../../tests/test_computer_agent.py) | 只读联合排查的路由与计划，限制工具和目标范围。 | 7 个方法。直接引用 [`computer_agent`](../../src/computer_agent.py)、[`computer_panel`](../../src/computer_panel.py)、[`game_capture_app`](../../src/game_capture_app.py) |
| [`tests/test_delivery.py`](../../tests/test_delivery.py) | 从交付目标到副本生成、ZIP 内容检查、执行中止、回退与撤销。 | 16 个方法。直接引用 [`builtin`](../../src/assistant/builtin.py)、[`catalog`](../../src/assistant/catalog.py)、[`outputs`](../../src/assistant/outputs.py) |
| [`tests/test_dependencies.py`](../../tests/test_dependencies.py) | 图边、严格依赖、并行候选与受阻分支。 | 3 个方法。直接引用 [`builtin`](../../src/assistant/builtin.py)、[`catalog`](../../src/assistant/catalog.py)、[`tasks`](../../src/assistant/tasks.py) |
| [`tests/test_desk_context.py`](../../tests/test_desk_context.py) | 近期活动、日期、备注和来源查询。 | 4 个方法。直接引用 [`builtin`](../../src/assistant/builtin.py)、[`catalog`](../../src/assistant/catalog.py)、[`tasks`](../../src/assistant/tasks.py) |
| [`tests/test_desk_control.py`](../../tests/test_desk_control.py) | 主页、运行时检查审批、扩展、安装和打包。 | 8 个方法。直接引用 [`install_desktop`](../../scripts/install_desktop.py)、[`package_planner`](../../scripts/package_planner.py)、[`builtin`](../../src/assistant/builtin.py) |
| [`tests/test_desk_flows.py`](../../tests/test_desk_flows.py) | 离线规划、引用绑定、错误分支、拒绝与流程评测。 | 8 个方法。直接引用 [`builtin`](../../src/assistant/builtin.py)、[`catalog`](../../src/assistant/catalog.py)、[`tasks`](../../src/assistant/tasks.py) |
| [`tests/test_desk_hub.py`](../../tests/test_desk_hub.py) | 资料库索引和版本、网页资料与工作现场管理。 | 5 个方法。直接引用 [`catalog`](../../src/assistant/catalog.py)、[`bridge`](../../src/desk/bridge.py)、[`hub`](../../src/desk/hub.py) |
| [`tests/test_desk_materials.py`](../../tests/test_desk_materials.py) | 材料要求、打包、文本与图片加工。 | 5 个方法。直接引用 [`catalog`](../../src/assistant/catalog.py)、[`materials`](../../src/desk/materials.py) |
| [`tests/test_desk_planning.py`](../../tests/test_desk_planning.py) | 口语目标、跨领域协作、建议计划与路由。 | 7 个方法。直接引用 [`builtin`](../../src/assistant/builtin.py)、[`catalog`](../../src/assistant/catalog.py)、[`outputs`](../../src/assistant/outputs.py) |
| [`tests/test_desk_rules.py`](../../tests/test_desk_rules.py) | 规则重启、文件夹观察、撤销和条件触发。 | 5 个方法。直接引用 [`proactive`](../../src/desk/proactive.py)、[`rules`](../../src/desk/rules.py) |
| [`tests/test_desk_sight.py`](../../tests/test_desk_sight.py) | 视觉框选、局部差异和相关输入限制。 | 4 个方法。直接引用 [`documents`](../../src/assistant/documents.py)、[`sight`](../../src/desk/sight.py) |
| [`tests/test_desk_system_lab.py`](../../tests/test_desk_system_lab.py) | 资源对照、配置与环境检查。 | 5 个方法。直接引用 [`telemetry`](../../src/desk/telemetry.py) |
| [`tests/test_desktop_experience.py`](../../tests/test_desktop_experience.py) | 重新匹配窗口和控件时复用经验的条件与拒绝路径。 | 5 个方法。直接引用 [`action_review`](../../src/action_review.py)、[`desktop_experience`](../../src/desktop_experience.py)、[`desktop_operator`](../../src/desktop_operator.py) |
| [`tests/test_desktop_operator.py`](../../tests/test_desktop_operator.py) | 窗口操作预览、有限循环与拒绝后重新规划。 | 5 个方法。直接引用 [`action_review`](../../src/action_review.py)、[`desktop_operator`](../../src/desktop_operator.py) |
| [`tests/test_desktop_workflows.py`](../../tests/test_desktop_workflows.py) | 桌面工作流、恢复性能试验与采样失败处理。 | 7 个方法。直接引用 [`file_desktop_task`](../../src/file_desktop_task.py)、[`folder_draft`](../../src/folder_draft.py)、[`game_capture`](../../src/game_capture.py) |
| [`tests/test_diagnostics.py`](../../tests/test_diagnostics.py) | 应用与网络故障判断、显式网络选择和复测。 | 4 个方法。直接引用 [`diagnostics`](../../src/diagnostics.py)、[`memory_workflow`](../../src/memory_workflow.py)、[`software_inventory`](../../src/software_inventory.py) |
| [`tests/test_disk_space.py`](../../tests/test_disk_space.py) | 目录范围、重复项建议、空间历史与明确恢复。 | 4 个方法。直接引用 [`action_review`](../../src/action_review.py)、[`disk_panel`](../../src/disk_panel.py)、[`disk_space`](../../src/disk_space.py) |

## 测试文件 E–M

| 文件 | 职责与使用时机 | 定义数与部分导入 |
|---|---|---|
| [`tests/test_everyday.py`](../../tests/test_everyday.py) | 日常快捷入口、设备、下载、软件维护与找回。 | 21 个方法。直接引用 [`builtin`](../../src/assistant/builtin.py)、[`catalog`](../../src/assistant/catalog.py)、[`outputs`](../../src/assistant/outputs.py) |
| [`tests/test_exchange.py`](../../tests/test_exchange.py) | 表格对齐、静态网页、文档交换与变换组合。改 page_text 先看这里。 | 12 个方法。直接引用 [`builtin`](../../src/assistant/builtin.py)、[`catalog`](../../src/assistant/catalog.py)、[`exchange`](../../src/assistant/exchange.py) |
| [`tests/test_file_agent.py`](../../tests/test_file_agent.py) | 精确文件名排序、候选身份、编号分派及越界拒绝。 | 3 个方法。直接引用 [`file_agent`](../../src/file_agent.py) |
| [`tests/test_file_assistant.py`](../../tests/test_file_assistant.py) | 文件内容证据、本机差异、分类整理和重开后回退。 | 4 个方法。直接引用 [`file_archives`](../../src/file_archives.py)、[`file_changes`](../../src/file_changes.py)、[`file_task_panel`](../../src/file_task_panel.py) |
| [`tests/test_folder_draft.py`](../../tests/test_folder_draft.py) | 持久草稿、撤销重做、用户应用与模型权限边界。 | 5 个方法。直接引用 [`file_agent`](../../src/file_agent.py)、[`folder_draft`](../../src/folder_draft.py) |
| [`tests/test_folder_views.py`](../../tests/test_folder_views.py) | 空目录、树形布局、路径悬停与预览显示。 | 3 个方法。直接引用 [`folder_views`](../../src/folder_views.py) |
| [`tests/test_game_capture.py`](../../tests/test_game_capture.py) | 窗口选择、截图权限、分组图库与保存行为。 | 8 个方法。直接引用 [`game_capture`](../../src/game_capture.py)、[`windows_game_capture`](../../src/windows_game_capture.py) |
| [`tests/test_game_conversation.py`](../../tests/test_game_conversation.py) | 游戏标识匹配、通用进程消歧、手册章节与对话。 | 4 个方法。直接引用 [`game_capture`](../../src/game_capture.py)、[`game_conversation`](../../src/game_conversation.py)、[`game_manuals`](../../src/game_manuals.py) |
| [`tests/test_game_manuals.py`](../../tests/test_game_manuals.py) | 手册查找顺序、章节、参考资料、历史与覆盖。 | 13 个方法。直接引用 [`game_manuals`](../../src/game_manuals.py)、[`search_audit`](../../src/search_audit.py) |
| [`tests/test_game_online.py`](../../tests/test_game_online.py) | 来源覆盖、检索范围和在线资料适配逻辑。 | 5 个方法。直接引用 [`browser_task`](../../src/browser_task.py)、[`game_capture`](../../src/game_capture.py)、[`game_conversation`](../../src/game_conversation.py) |
| [`tests/test_game_performance.py`](../../tests/test_game_performance.py) | 性能证据链、缺失指标、范围和歧义处理。 | 5 个方法。直接引用 [`game_performance`](../../src/game_performance.py) |
| [`tests/test_game_workflows.py`](../../tests/test_game_workflows.py) | 游戏专项入口和配置、迁移、录像等工具工作流。 | 11 个方法。直接引用 [`catalog`](../../src/assistant/catalog.py)、[`game_panel`](../../src/companion/game_panel.py)、[`games`](../../src/companion/games.py) |
| [`tests/test_handoff_docs.py`](../../tests/test_handoff_docs.py) | 生成工具目录、协议样例和隔离规划包的一致性。 | 1 个方法。直接引用 [`check_handoff`](../../scripts/check_handoff.py)、[`builtin`](../../src/assistant/builtin.py) |
| [`tests/test_holdout.py`](../../tests/test_holdout.py) | 保留样本与评分边界、公开回放和精确计划执行条件。 | 4 个方法。直接引用 [`check_holdout`](../../scripts/check_holdout.py)、[`tasks`](../../src/assistant/tasks.py) |
| [`tests/test_inference.py`](../../tests/test_inference.py) | 模拟规划回放、本地优先与显式路由选择。 | 5 个方法。直接引用 [`check_inference`](../../scripts/check_inference.py)、[`builtin`](../../src/assistant/builtin.py)、[`panel`](../../src/assistant/panel.py) |
| [`tests/test_intent.py`](../../tests/test_intent.py) | 意图限制、拒绝、空分支、备份变化和证据不完整。 | 7 个方法。直接引用 [`builtin`](../../src/assistant/builtin.py)、[`catalog`](../../src/assistant/catalog.py)、[`outputs`](../../src/assistant/outputs.py) |
| [`tests/test_memory_selection.py`](../../tests/test_memory_selection.py) | 标题候选展开、跳过、选中记忆与回答上下文边界。 | 6 个方法。直接引用 [`memory_selection`](../../src/memory_selection.py) |
| [`tests/test_memory_workflow.py`](../../tests/test_memory_workflow.py) | 两类向量持久化、重开、旧标题回填与关联检索。 | 3 个方法。直接引用 [`memory_selection`](../../src/memory_selection.py)、[`memory_workflow`](../../src/memory_workflow.py) |
| [`tests/test_meter.py`](../../tests/test_meter.py) | 用量归一化、进程内账本与计量记录。 | 4 个方法。直接引用 [`meter`](../../src/assistant/meter.py)、[`runtime`](../../src/assistant/runtime.py)、[`desktop_forms`](../../src/desktop_forms.py) |
| [`tests/test_mod_agent.py`](../../tests/test_mod_agent.py) | 模组依赖解析、版本约束、冲突检查和单项部署。 | 26 个方法。直接引用 [`mod_panel`](../../src/mod_panel.py)、[`agent`](../../src/mods/agent.py)、[`catalog`](../../src/mods/catalog.py) |
| [`tests/test_mod_quick.py`](../../tests/test_mod_quick.py) | 多游戏批处理、规则覆盖、请求复用与安装方案边界。 | 35 个方法。直接引用 [`adapt`](../../src/mods/adapt.py)、[`batch`](../../src/mods/batch.py)、[`layouts`](../../src/mods/layouts.py) |

## 测试文件 N–Z

| 文件 | 职责与使用时机 | 定义数与部分导入 |
|---|---|---|
| [`tests/test_patterns.py`](../../tests/test_patterns.py) | 历史步骤模式挖掘、组合和可复用草稿。 | 3 个方法。直接引用 [`builtin`](../../src/assistant/builtin.py)、[`catalog`](../../src/assistant/catalog.py)、[`tasks`](../../src/assistant/tasks.py) |
| [`tests/test_planner_roundtrip.py`](../../tests/test_planner_roundtrip.py) | 一次计划后的后续规划与结果回传。 | 1 个方法。直接引用 [`builtin`](../../src/assistant/builtin.py)、[`catalog`](../../src/assistant/catalog.py)、[`meter`](../../src/assistant/meter.py) |
| [`tests/test_readiness.py`](../../tests/test_readiness.py) | 资源预估、版本变更、安装夹具与中文路由。 | 4 个方法。直接引用 [`check_workbench`](../../scripts/check_workbench.py)、[`install_desktop`](../../scripts/install_desktop.py)、[`control`](../../src/desk/control.py) |
| [`tests/test_recall.py`](../../tests/test_recall.py) | 本机检索的关联跳转、范围、缓存失效与近重复候选。 | 9 个方法。直接引用 [`recall`](../../src/assistant/recall.py)、[`memory_history`](../../src/memory_history.py)、[`memory_workflow`](../../src/memory_workflow.py) |
| [`tests/test_reconcile.py`](../../tests/test_reconcile.py) | 网页、表格和通知的交叉核对，任务重开与中间结果复用。 | 10 个方法。直接引用 [`builtin`](../../src/assistant/builtin.py)、[`catalog`](../../src/assistant/catalog.py)、[`exchange`](../../src/assistant/exchange.py) |
| [`tests/test_rehearsal.py`](../../tests/test_rehearsal.py) | 临时演练隔离、离线约束、失败及停止。 | 3 个方法。直接引用 [`rehearsal`](../../src/desk/rehearsal.py)、[`studio`](../../src/desk/studio.py) |
| [`tests/test_revisions.py`](../../tests/test_revisions.py) | 部分重做、重排、输出变化及不可兼容的版本选择。 | 4 个方法。直接引用 [`builtin`](../../src/assistant/builtin.py)、[`catalog`](../../src/assistant/catalog.py)、[`exchange`](../../src/assistant/exchange.py) |
| [`tests/test_screenshot_assistant.py`](../../tests/test_screenshot_assistant.py) | 单次截图提问、复核后写记忆及依据检查。 | 5 个方法。直接引用 [`game_capture`](../../src/game_capture.py)、[`memory_selection`](../../src/memory_selection.py)、[`memory_workflow`](../../src/memory_workflow.py) |
| [`tests/test_search_audit.py`](../../tests/test_search_audit.py) | 外部检索批次隔离、非可信文字和提示注入检查。 | 5 个方法。直接引用 [`search_audit`](../../src/search_audit.py) |
| [`tests/test_settings.py`](../../tests/test_settings.py) | 设置路由、启动项选择、应用确认与重开后还原。 | 5 个方法。直接引用 [`action_review`](../../src/action_review.py)、[`settings_power`](../../src/settings_power.py)、[`settings_workflow`](../../src/settings_workflow.py) |
| [`tests/test_software.py`](../../tests/test_software.py) | 软件清单、本机线索、安装更新和移除路径。 | 4 个方法。直接引用 [`action_review`](../../src/action_review.py)、[`software_advisor`](../../src/software_advisor.py)、[`software_inventory`](../../src/software_inventory.py) |
| [`tests/test_study.py`](../../tests/test_study.py) | 学习办公快捷分派及未经批准不可发布等约束。 | 25 个方法。直接引用 [`builtin`](../../src/assistant/builtin.py)、[`catalog`](../../src/assistant/catalog.py)、[`outputs`](../../src/assistant/outputs.py) |
| [`tests/test_system_tools.py`](../../tests/test_system_tools.py) | 系统管理目录、聊天快捷入口和各专项操作边界。 | 29 个方法。直接引用 [`builtin`](../../src/assistant/builtin.py)、[`game_capture_app`](../../src/game_capture_app.py)、[`software_inventory`](../../src/software_inventory.py) |
| [`tests/test_task_continuity.py`](../../tests/test_task_continuity.py) | 计划差异、重排重试、父项变化、取消补充及待办保留。 | 12 个方法。直接引用 [`builtin`](../../src/assistant/builtin.py)、[`catalog`](../../src/assistant/catalog.py)、[`panel`](../../src/assistant/panel.py) |

## tests

| 文件 | 职责与使用时机 | 定义数与部分导入 |
|---|---|---|
| [`tests/.gitkeep`](../../tests/.gitkeep) | 早期保留测试目录的占位，不是测试入口。 |  |
