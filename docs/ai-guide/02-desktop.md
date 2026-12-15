# 桌面宿主与专项助手（66 个文件）

[返回 AI 入口](README.md) · [工具 ID 反查](08-tools.md)

这些文件直接位于 src 下。历史文件名不一定反映今天的职责。

第三列给出建议阅读的定义，以及一份静态扫描到直接导入该模块的测试（若有）。导入关系只用于定位，不能证明所有分支都经过验证。行号对应 c38d802，后续移动时按符号名搜索。

## 主程序、桌面操作、浏览器与通用服务

| 文件 | 职责与使用时机 | 建议入口 |
|---|---|---|
| [`src/game_capture_app.py`](../../src/game_capture_app.py) | Windows 实际主程序。main 建根窗口和本机服务，CaptureApp 组装 Dashboard、聊天与专项面板，open_task_panel 分派工具。 | [`main`](../../src/game_capture_app.py#L598) · [`CaptureApp`](../../src/game_capture_app.py#L76)<br>[`test_study`](../../tests/test_study.py) |
| [`src/desktop_forms.py`](../../src/desktop_forms.py) | 共享 Tk 表单和结构化模型请求助手。排查选项表单或结构化响应时查看。 | [`Form`](../../src/desktop_forms.py#L29) · [`chat_endpoint`](../../src/desktop_forms.py#L11)<br>[`test_meter`](../../tests/test_meter.py) |
| [`src/model_endpoint.py`](../../src/model_endpoint.py) | 通用文本、视觉、嵌入传输层。处理模型配置、请求与响应，桌面直连和云端服务都会用到。 | [`Endpoint`](../../src/model_endpoint.py#L23)<br>[`test_planner_roundtrip`](../../tests/test_planner_roundtrip.py) |
| [`src/action_review.py`](../../src/action_review.py) | 对提议动作做本轮风险判断与确认处理。命令文本是待审数据，不在这里执行。 | [`Review`](../../src/action_review.py#L45) · [`Denial`](../../src/action_review.py#L64)<br>[`test_action_review`](../../tests/test_action_review.py) |
| [`src/review_panel.py`](../../src/review_panel.py) | 在界面展示风险及附加解释，让用户做最终选择。与任务步骤的一次性 Approval 分别维护。 | [`ReviewQueue`](../../src/review_panel.py#L96) · [`explain`](../../src/review_panel.py#L21)<br>[`test_action_review`](../../tests/test_action_review.py) |
| [`src/computer_agent.py`](../../src/computer_agent.py) | 组合多项只读电脑检查，形成检查计划和证据。它只服务联合排查。 | [`run`](../../src/computer_agent.py#L178) · [`requested`](../../src/computer_agent.py#L47)<br>[`test_computer_agent`](../../tests/test_computer_agent.py) |
| [`src/computer_panel.py`](../../src/computer_panel.py) | 联合检查预览、执行及可选模型解释界面。用户选择检查范围。 | [`ComputerPanel`](../../src/computer_panel.py#L14)<br>[`test_computer_agent`](../../tests/test_computer_agent.py) |
| [`src/desktop_operator.py`](../../src/desktop_operator.py) | 单窗口桌面操作循环。一次观察对应一次决策，限制可用动作和目标。 | [`run`](../../src/desktop_operator.py#L146) · [`requested`](../../src/desktop_operator.py#L85)<br>[`test_desktop_operator`](../../tests/test_desktop_operator.py) |
| [`src/desktop_uia.py`](../../src/desktop_uia.py) | 在短期隔离客户端中读取 Windows UI Automation 控件。查提供程序卡住或超时。 | [`main`](../../src/desktop_uia.py#L161) · [`Reader`](../../src/desktop_uia.py#L30) |
| [`src/windows_operator.py`](../../src/windows_operator.py) | 核对前台窗口和原生输入目标，管理显式启用的单次输入回退。 | [`Mouse`](../../src/windows_operator.py#L18) · [`Keyboard`](../../src/windows_operator.py#L23) |
| [`src/operator_panel.py`](../../src/operator_panel.py) | 桌面操作助手窗口，选择目标、预览并逐次核准，处理暂停与继续。 | [`OperatorPanel`](../../src/operator_panel.py#L27) |
| [`src/desktop_experience.py`](../../src/desktop_experience.py) | 在个人记忆库中存取用户确认过的 UIA 操作经验，重新定位控件时仍需核验。 | [`App`](../../src/desktop_experience.py#L27) · [`Step`](../../src/desktop_experience.py#L53)<br>[`test_desktop_experience`](../../tests/test_desktop_experience.py) |
| [`src/experience_panel.py`](../../src/experience_panel.py) | 操作经验的审核、保存与删除界面。学习的步骤由用户确认。 | [`confirm_lesson`](../../src/experience_panel.py#L11) · [`show_history`](../../src/experience_panel.py#L36) |
| [`src/browser_panel.py`](../../src/browser_panel.py) | 用户选择公开网页和授权范围的窗口。与本机 HTML 转换工具走不同路径。 | [`browser_auditor`](../../src/browser_panel.py#L28) · [`open_browser_task`](../../src/browser_panel.py#L38) |
| [`src/browser_task.py`](../../src/browser_task.py) | 约束访问范围、导航、控件操作和审计的浏览器任务逻辑，后端可替换以便测试。 | [`BrowserScope`](../../src/browser_task.py#L13) · [`BrowserTaskResult`](../../src/browser_task.py#L56)<br>[`test_browser_task`](../../tests/test_browser_task.py) |
| [`src/playwright_browser.py`](../../src/playwright_browser.py) | 用 Playwright 建隔离浏览器上下文，映射允许的网页控件和实际交互。 | [`PlaywrightBrowser`](../../src/playwright_browser.py#L31) · [`launch_browser`](../../src/playwright_browser.py#L136)<br>[`test_browser_task`](../../tests/test_browser_task.py) |
| [`src/search_audit.py`](../../src/search_audit.py) | 隔离、检查外部检索结果中的指令风险，只把经处理的信息作为数据提供给后续步骤。 | [`AuditVerdict`](../../src/search_audit.py#L28) · [`SearchAuditRejected`](../../src/search_audit.py#L34)<br>[`test_search_audit`](../../tests/test_search_audit.py) |
| [`src/.gitkeep`](../../src/.gitkeep) | 早期保留源码目录的空占位，不是运行入口。 |  |

## 记忆、截图和内存整理

| 文件 | 职责与使用时机 | 建议入口 |
|---|---|---|
| [`src/memory_selection.py`](../../src/memory_selection.py) | 标题筛选、编号展开、跳过和带命中记忆回答的独立编排。适合先读选择算法。 | [`Memory`](../../src/memory_selection.py#L23) · [`answer_with_memory`](../../src/memory_selection.py#L79)<br>[`test_memory_selection`](../../tests/test_memory_selection.py) |
| [`src/memory_workflow.py`](../../src/memory_workflow.py) | MemoryStore 管向量及截图依据，run_turn 组织对话、召回与关联查询。核对模型空间和版本。 | [`MemoryStore`](../../src/memory_workflow.py#L29) · [`run_turn`](../../src/memory_workflow.py#L148)<br>[`test_memory_workflow`](../../tests/test_memory_workflow.py) |
| [`src/memory_history.py`](../../src/memory_history.py) | 个人知识版本、冲突、失效、反馈与统计。避免把旧版内容重新当成现行事实。 | [`setup`](../../src/memory_history.py#L15) · [`live`](../../src/memory_history.py#L37)<br>[`test_recall`](../../tests/test_recall.py) |
| [`src/memory_cleanup_settings.py`](../../src/memory_cleanup_settings.py) | Windows 内存整理参数读写范围。这里的内存指 RAM，不是长期记忆数据库。 | [`CleanupSettings`](../../src/memory_cleanup_settings.py#L47) · [`read_settings`](../../src/memory_cleanup_settings.py#L12)<br>[`test_desktop_workflows`](../../tests/test_desktop_workflows.py) |
| [`src/cleanup_panel.py`](../../src/cleanup_panel.py) | 内存整理参数界面和用户独立触发入口。实际整理权限与 AI 可修改的设置分离。 | [`CleanupPanel`](../../src/cleanup_panel.py#L10) |
| [`src/screenshot_assistant.py`](../../src/screenshot_assistant.py) | 将用户指定截图用于一轮问答或有证据的记忆建议，区分询问与写入。 | [`ScreenshotDraft`](../../src/screenshot_assistant.py#L57) · [`ScreenshotAssistant`](../../src/screenshot_assistant.py#L63)<br>[`test_screenshot_assistant`](../../tests/test_screenshot_assistant.py) |
| [`src/screenshot_panel.py`](../../src/screenshot_panel.py) | 截图库问答、记忆确认和连接管理界面，提供多处桌面服务依赖。 | [`ScreenshotPanel`](../../src/screenshot_panel.py#L26) · [`export_capture`](../../src/screenshot_panel.py#L14) |

## 文件检索、移动与目录预览

| 文件 | 职责与使用时机 | 建议入口 |
|---|---|---|
| [`src/file_agent.py`](../../src/file_agent.py) | 在用户指定根目录内建立文件候选、身份校验和查找操作，后续按确认过的编号访问。 | [`FileAgent`](../../src/file_agent.py#L67) · [`windows_action`](../../src/file_agent.py#L37)<br>[`test_file_agent`](../../tests/test_file_agent.py) |
| [`src/file_desktop_task.py`](../../src/file_desktop_task.py) | 把用户授权的桌面文件请求接入受限文件工具，组织输入与执行上下文。 | [`DesktopFileAgent`](../../src/file_desktop_task.py#L5) · [`desktop_file_task`](../../src/file_desktop_task.py#L30)<br>[`test_action_review`](../../tests/test_action_review.py) |
| [`src/file_task_panel.py`](../../src/file_task_panel.py) | 专项文件任务窗口、本地快捷动作和独立回执查看。不同于通用任务中心。 | [`Options`](../../src/file_task_panel.py#L29) · [`history`](../../src/file_task_panel.py#L59)<br>[`test_file_assistant`](../../tests/test_file_assistant.py) |
| [`src/file_archives.py`](../../src/file_archives.py) | 生成和检查 ZIP 打包提案，实际发布由桌面宿主负责。 | [`ArchivePlan`](../../src/file_archives.py#L17)<br>[`test_file_assistant`](../../tests/test_file_assistant.py) |
| [`src/file_changes.py`](../../src/file_changes.py) | 无覆盖移动、执行游标、持久化记录和回退。排查中断后重复移动先看这里。 | [`parents`](../../src/file_changes.py#L10) · [`check_file`](../../src/file_changes.py#L14)<br>[`test_file_assistant`](../../tests/test_file_assistant.py) |
| [`src/file_groups.py`](../../src/file_groups.py) | 针对单个下载或桌面目录生成确定性分组建议。 | [`relationships`](../../src/file_groups.py#L19) · [`organize`](../../src/file_groups.py#L35) |
| [`src/file_insights.py`](../../src/file_insights.py) | 为单次任务建立本机文档内容索引，保留本地摘录与证据边界。 | [`Insights`](../../src/file_insights.py#L149) · [`scan`](../../src/file_insights.py#L28) |
| [`src/folder_draft.py`](../../src/folder_draft.py) | 保存可撤销、重做的目录调整草稿。预览阶段不直接改变真实文件。 | [`FolderDraft`](../../src/folder_draft.py#L26)<br>[`test_folder_draft`](../../tests/test_folder_draft.py) |
| [`src/folder_preview.py`](../../src/folder_preview.py) | 读取草稿数据库，呈现目录变更与用户确认入口。 | [`show`](../../src/folder_preview.py#L12) |
| [`src/folder_views.py`](../../src/folder_views.py) | 生成某个草稿版本的只读树形图和资源管理器式视图，负责路径与布局展示。 | [`PathHover`](../../src/folder_views.py#L97) · [`FolderViews`](../../src/folder_views.py#L134)<br>[`test_folder_views`](../../tests/test_folder_views.py) |

## 空间、软件、设置与诊断

| 文件 | 职责与使用时机 | 建议入口 |
|---|---|---|
| [`src/diagnostics.py`](../../src/diagnostics.py) | 独立于 Windows API 的诊断分析、同范围比较与复测判断，便于离线测试。 | [`Scope`](../../src/diagnostics.py#L37) · [`Finding`](../../src/diagnostics.py#L51)<br>[`test_diagnostics`](../../tests/test_diagnostics.py) |
| [`src/diagnostic_panel.py`](../../src/diagnostic_panel.py) | 用户启动故障诊断、选择问题并在相同范围复测的界面。 | [`DiagnosticPanel`](../../src/diagnostic_panel.py#L19) |
| [`src/windows_diagnostics.py`](../../src/windows_diagnostics.py) | Windows 本地探针与受限 PowerShell 采集。外部网络探测另行选择。 | [`powershell`](../../src/windows_diagnostics.py#L133) · [`probe`](../../src/windows_diagnostics.py#L151) |
| [`src/disk_space.py`](../../src/disk_space.py) | 统计指定范围的磁盘占用、大文件和重复线索，扫描结果本身不授予写权限。 | [`Item`](../../src/disk_space.py#L112) · [`Report`](../../src/disk_space.py#L135)<br>[`test_disk_space`](../../tests/test_disk_space.py) |
| [`src/disk_store.py`](../../src/disk_store.py) | 本地空间历史与隔离操作日志，用户可按记录恢复。 | [`Receipt`](../../src/disk_store.py#L24) · [`SpaceStore`](../../src/disk_store.py#L68) |
| [`src/disk_advisor.py`](../../src/disk_advisor.py) | 依据当前空间报告给出只读建议，建议编号需由宿主重新映射。 | [`advise`](../../src/disk_advisor.py#L13) |
| [`src/disk_panel.py`](../../src/disk_panel.py) | 绑定扫描范围、展示建议并由用户决定隔离或恢复的磁盘管理窗口。 | [`DiskPanel`](../../src/disk_panel.py#L49) · [`stamp`](../../src/disk_panel.py#L17)<br>[`test_disk_space`](../../tests/test_disk_space.py) |
| [`src/software_inventory.py`](../../src/software_inventory.py) | 汇总 Windows 软件清单、变动与本机证据，不执行安装。 | [`App`](../../src/software_inventory.py#L43) · [`SoftwareLog`](../../src/software_inventory.py#L96)<br>[`test_everyday`](../../tests/test_everyday.py) |
| [`src/software_advisor.py`](../../src/software_advisor.py) | 把公开检索请求和候选建议限制到已有软件记录。 | [`software_request`](../../src/software_advisor.py#L14) · [`advise`](../../src/software_advisor.py#L21)<br>[`test_software`](../../tests/test_software.py) |
| [`src/software_packages.py`](../../src/software_packages.py) | WinGet 的受限适配。将复核过的安装、升级或卸载计划交给宿主执行。 | [`WindowsRunner`](../../src/software_packages.py#L24) · [`Package`](../../src/software_packages.py#L45)<br>[`test_everyday`](../../tests/test_everyday.py) |
| [`src/software_panel.py`](../../src/software_panel.py) | 软件清单、候选比对、确认与安装管理界面。 | [`SoftwarePanel`](../../src/software_panel.py#L14) |
| [`src/settings_workflow.py`](../../src/settings_workflow.py) | 识别设置需求，限制可提议的设置动作，协调检查与预览。 | [`Suggestion`](../../src/settings_workflow.py#L52) · [`route`](../../src/settings_workflow.py#L59)<br>[`test_settings`](../../tests/test_settings.py) |
| [`src/windows_settings.py`](../../src/windows_settings.py) | 封装固定 Windows 设置接口。具体系统参数由宿主控制。 | [`NativePower`](../../src/windows_settings.py#L50) · [`require_windows`](../../src/windows_settings.py#L27)<br>[`test_settings`](../../tests/test_settings.py) |
| [`src/settings_power.py`](../../src/settings_power.py) | 电源设置的预览绑定、执行后回读、持久化撤销记录。 | [`Change`](../../src/settings_power.py#L25) · [`Plan`](../../src/settings_power.py#L32)<br>[`test_settings`](../../tests/test_settings.py) |
| [`src/settings_panel.py`](../../src/settings_panel.py) | 检查、预览、批准、验证与恢复系统设置的 UI。 | [`SettingsPanel`](../../src/settings_panel.py#L20) |

## 游戏、性能与模组

| 文件 | 职责与使用时机 | 建议入口 |
|---|---|---|
| [`src/game_capture.py`](../../src/game_capture.py) | 单次截图的核心流程与按游戏隔离的本地图库。 | [`GameWindow`](../../src/game_capture.py#L17) · [`Display`](../../src/game_capture.py#L25)<br>[`test_game_capture`](../../tests/test_game_capture.py) |
| [`src/windows_game_capture.py`](../../src/windows_game_capture.py) | Windows 窗口、进程与原生截图适配，单次采集在受限子进程进行。 | [`MonitorInfo`](../../src/windows_game_capture.py#L15) · [`Windows`](../../src/windows_game_capture.py#L22)<br>[`test_game_capture`](../../tests/test_game_capture.py) |
| [`src/game_chat_panel.py`](../../src/game_chat_panel.py) | 游戏聊天主窗口，收集用户消息、展示回答并处理模型请求确认。 | [`GameChatPanel`](../../src/game_chat_panel.py#L14) |
| [`src/game_conversation.py`](../../src/game_conversation.py) | 识别游戏、选择对应手册章节、编排一轮游戏对话。 | [`GameIdentity`](../../src/game_conversation.py#L39) · [`GameCatalog`](../../src/game_conversation.py#L50)<br>[`test_game_conversation`](../../tests/test_game_conversation.py) |
| [`src/game_manuals.py`](../../src/game_manuals.py) | 按游戏和章节加载资料，处理本地覆盖、版本与缺失手册的建册流程。 | [`read_graphics_manual`](../../src/game_manuals.py#L46)<br>[`test_game_manuals`](../../tests/test_game_manuals.py) |
| [`src/game_online.py`](../../src/game_online.py) | 管理游戏公开信息来源目录与按范围检索的规则，查来源支持范围。 | [`GameSource`](../../src/game_online.py#L27) · [`GameSourceCatalog`](../../src/game_online.py#L35)<br>[`test_game_online`](../../tests/test_game_online.py) |
| [`src/game_online_service.py`](../../src/game_online_service.py) | 把游戏资料来源接到搜索、浏览器和结果审查适配器。 | [`configured_online`](../../src/game_online_service.py#L15) |
| [`src/game_research_service.py`](../../src/game_research_service.py) | 为缺失游戏手册的独立研究流程提供桌面模型与资料适配。 | [`LocalGameRegistry`](../../src/game_research_service.py#L31) · [`brave_search`](../../src/game_research_service.py#L16)<br>[`test_desktop_workflows`](../../tests/test_desktop_workflows.py) |
| [`src/research_panel.py`](../../src/research_panel.py) | 登记缺失游戏、确认研究和查看建册进度的用户界面。 | [`ResearchPanel`](../../src/research_panel.py#L10) |
| [`src/game_dps.py`](../../src/game_dps.py) | 按观察或确认过的数据计算游戏轮次伤害估计，区分输入与推断。 | [`rotation_dps`](../../src/game_dps.py#L28) · [`parse_hit_lines`](../../src/game_dps.py#L71)<br>[`test_desktop_workflows`](../../tests/test_desktop_workflows.py) |
| [`src/dps_panel.py`](../../src/dps_panel.py) | 伤害计算的输入确认窗口。截图识别结果需经用户核对。 | [`open_dps`](../../src/dps_panel.py#L32) |
| [`src/game_performance.py`](../../src/game_performance.py) | 分析绑定进程和帧时间记录，形成只读性能报告并标明缺失指标。 | [`number`](../../src/game_performance.py#L21) · [`percentile`](../../src/game_performance.py#L29)<br>[`test_game_performance`](../../tests/test_game_performance.py) |
| [`src/performance_tuning.py`](../../src/performance_tuning.py) | 单次只改一个条件的性能试验，保存前后读数、复测条件与试验进度。 | [`TuningLog`](../../src/performance_tuning.py#L14) · [`read_hardware_sensors`](../../src/performance_tuning.py#L165)<br>[`test_mod_agent`](../../tests/test_mod_agent.py) |
| [`src/performance_panel.py`](../../src/performance_panel.py) | 性能调优的操作面板，在用户确认后采样、记录和复测。 | [`PerformancePanel`](../../src/performance_panel.py#L14) |
| [`src/mod_panel.py`](../../src/mod_panel.py) | 专门处理 Prism 实例的桌面界面。多游戏批量操作另走 mod_quick_panel。 | [`ModPanel`](../../src/mod_panel.py#L56) · [`mod_request`](../../src/mod_panel.py#L25)<br>[`test_mod_agent`](../../tests/test_mod_agent.py) |
| [`src/mod_quick_panel.py`](../../src/mod_quick_panel.py) | 多游戏模组批量规划、预览和授权界面，分离每项实际安装权限。 | [`QuickPanel`](../../src/mod_quick_panel.py#L21) |
