# 任务中心与工作台（52 个文件）

[返回 AI 入口](README.md) · [工具 ID 反查](08-tools.md)

从按钮到计划、审批、执行和证据。先读总览里的两步示例，再按模块查表。

第三列给出建议阅读的定义，以及一份静态扫描到直接导入该模块的测试（若有）。导入关系只用于定位，不能证明所有分支都经过验证。行号对应 c38d802，后续移动时按符号名搜索。

## src/assistant

| 文件 | 职责与使用时机 | 建议入口 |
|---|---|---|
| [`src/assistant/__init__.py`](../../src/assistant/__init__.py) | 标记统一调度包。也是云端打包白名单成员，别在这里引入 Tk 或 Windows 依赖。 | 看文件顶层定义 |
| [`src/assistant/builtin.py`](../../src/assistant/builtin.py) | build() 组装 Catalog，装载固定检查、专项面板和六个注册模块。查“某工具为什么不在菜单里”先从这里回溯。 | [`build`](../../src/assistant/builtin.py#L119)<br>[`test_handoff_docs`](../../tests/test_handoff_docs.py) |
| [`src/assistant/catalog.py`](../../src/assistant/catalog.py) | 定义 Tool、Catalog、Output、Context 和参数验证。工具说明可供规划器看，执行回调和用户选择只留在客户端。 | [`Catalog`](../../src/assistant/catalog.py#L66) · [`Context`](../../src/assistant/catalog.py#L124) · [`Output`](../../src/assistant/catalog.py#L114)<br>[`test_assistant_tasks`](../../tests/test_assistant_tasks.py) |
| [`src/assistant/panel.py`](../../src/assistant/panel.py) | 任务中心窗口。建立任务、选输入、预览、批准、规划、执行、核对、重试与撤回的交汇处。按方法读，不要整文件当提示词。 | [`TaskCenter`](../../src/assistant/panel.py#L78)<br>[`test_assistant_tasks`](../../tests/test_assistant_tasks.py) |
| [`src/assistant/tasks.py`](../../src/assistant/tasks.py) | Journal 管 SQLite 和修订号，Session 管队列、决策、证据、恢复与撤回。状态不对先对照 change、claim、record。 | [`Session`](../../src/assistant/tasks.py#L85) · [`Journal`](../../src/assistant/tasks.py#L35)<br>[`test_assistant_tasks`](../../tests/test_assistant_tasks.py) |
| [`src/assistant/protocol.py`](../../src/assistant/protocol.py) | 规划提示词和五种 JSON 动作的字段、编号与数量检查。改协议要同时查云端和桌面端。 | [`validate`](../../src/assistant/protocol.py#L14)<br>[`test_planner_roundtrip`](../../tests/test_planner_roundtrip.py) |
| [`src/assistant/runtime.py`](../../src/assistant/runtime.py) | 同文件有两端。Runtime 发请求和协商，create_app 接入 SDK，decide 调用文本模型并检查回复。 | [`Runtime`](../../src/assistant/runtime.py#L124) · [`create_app`](../../src/assistant/runtime.py#L96) · [`decide`](../../src/assistant/runtime.py#L68)<br>[`test_assistant_runtime`](../../tests/test_assistant_runtime.py) |
| [`src/assistant/workflow.py`](../../src/assistant/workflow.py) | 东京民宿低代码工作流的独立适配器，处理地址、鉴权样式及结果提取。与上面的通用规划服务分开配置。 | [`register`](../../src/assistant/workflow.py#L120) · [`WorkflowEndpoint`](../../src/assistant/workflow.py#L19)<br>[`test_agentarts_workflow`](../../tests/test_agentarts_workflow.py) |
| [`src/assistant/approval.py`](../../src/assistant/approval.py) | 按任务版本、输入身份和预览生成短期一次性许可，消费时重新检查。目标变化后不可沿用。 | [`Approval`](../../src/assistant/approval.py#L29) · [`fingerprint`](../../src/assistant/approval.py#L19)<br>[`test_assistant_tasks`](../../tests/test_assistant_tasks.py) |
| [`src/assistant/outputs.py`](../../src/assistant/outputs.py) | 限制输入、生成专属输出目录、发布副本、按回执重读文件并支持撤回。查指纹不符从 verified_files 看起。 | [`publish`](../../src/assistant/outputs.py#L50) · [`verified_files`](../../src/assistant/outputs.py#L105)<br>[`test_assistant_files`](../../tests/test_assistant_files.py) |
| [`src/assistant/exchange.py`](../../src/assistant/exchange.py) | 静态网页、表格、演示文稿与文件交换工具。查主线的 CARDS、page、transform、run、register 和 suggest。 | [`run`](../../src/assistant/exchange.py#L332) · [`transform`](../../src/assistant/exchange.py#L293) · [`register`](../../src/assistant/exchange.py#L353)<br>[`test_exchange`](../../tests/test_exchange.py) |
| [`src/assistant/documents.py`](../../src/assistant/documents.py) | 处理本机文档、图像、OCR 和音视频转换；约束允许的输入与转换选项。 | [`register`](../../src/assistant/documents.py#L172) · [`xlsx`](../../src/assistant/documents.py#L15)<br>[`test_desk_sight`](../../tests/test_desk_sight.py) |
| [`src/assistant/transfer.py`](../../src/assistant/transfer.py) | 查找存档、生成备份、恢复到新位置、迁移及下载等受限工具。备份和恢复不是同一个动作。 | [`register`](../../src/assistant/transfer.py#L217) · [`packed`](../../src/assistant/transfer.py#L28)<br>[`test_everyday`](../../tests/test_everyday.py) |
| [`src/assistant/machine.py`](../../src/assistant/machine.py) | 将设备、进程、环境、剪贴板、窗口与启动等封装为预定义动作，划分本机详情和可返回摘要。 | [`register`](../../src/assistant/machine.py#L297) · [`windows`](../../src/assistant/machine.py#L26)<br>[`test_assistant_machine`](../../tests/test_assistant_machine.py) |
| [`src/assistant/budget.py`](../../src/assistant/budget.py) | 预估规划消耗并检查本地限额。预算预估不能代替服务商账单。 | [`validate`](../../src/assistant/budget.py#L18) · [`totals`](../../src/assistant/budget.py#L28)<br>[`test_assistant_tasks`](../../tests/test_assistant_tasks.py) |
| [`src/assistant/meter.py`](../../src/assistant/meter.py) | 按布局编码状态、归一化用量并记录进程内分阶段统计。查布局 G、未知命中量和重复计费统计。 | [`encode`](../../src/assistant/meter.py#L16) · [`normalize`](../../src/assistant/meter.py#L24)<br>[`test_meter`](../../tests/test_meter.py) |
| [`src/assistant/knowledge.py`](../../src/assistant/knowledge.py) | 用户检查和修改偏好、纠错、经验与知识候选的交互入口。写入前确认内容。 | [`Knowledge`](../../src/assistant/knowledge.py#L15) |
| [`src/assistant/recall.py`](../../src/assistant/recall.py) | 本地经验索引、作用域、相似项与关联检索。检索到的候选还需要选择才能用于规划。 | [`Index`](../../src/assistant/recall.py#L115)<br>[`test_recall`](../../tests/test_recall.py) |

## src/desk

| 文件 | 职责与使用时机 | 建议入口 |
|---|---|---|
| [`src/desk/__init__.py`](../../src/desk/__init__.py) | TOOLS 描述工作台专项入口，open_desk 按键动态加载模块。静态导入图可能漏掉这条边。 | [`requested`](../../src/desk/__init__.py#L29) · [`open_desk`](../../src/desk/__init__.py#L24) |
| [`src/desk/dashboard.py`](../../src/desk/dashboard.py) | 工作台首页、任务列表、目录检索和模型管理。创建目标进入 TaskCenter，模型选择影响后续路由。 | [`Dashboard`](../../src/desk/dashboard.py#L25) · [`Admin`](../../src/desk/dashboard.py#L256)<br>[`test_desk_control`](../../tests/test_desk_control.py) |
| [`src/desk/control.py`](../../src/desk/control.py) | 首页数据投影、运行时探测、连接角色和数据型扩展校验。只配置连接与主动请求是两个动作。 | [`validate_extension`](../../src/desk/control.py#L17) · [`flow`](../../src/desk/control.py#L45)<br>[`test_desk_control`](../../tests/test_desk_control.py) |
| [`src/desk/planning.py`](../../src/desk/planning.py) | 分析自然语言和专项领域，提出本地步骤；也负责受限并行检查和面板交接。 | [`propose`](../../src/desk/planning.py#L97) · [`parallel`](../../src/desk/planning.py#L150)<br>[`test_desk_planning`](../../tests/test_desk_planning.py) |
| [`src/desk/flows.py`](../../src/desk/flows.py) | 决定 offline、direct 或 agentarts，预选工具说明，编辑分支、回退与重复流程草稿。 | [`route`](../../src/desk/flows.py#L16) · [`first_manuals`](../../src/desk/flows.py#L43)<br>[`test_desk_flows`](../../tests/test_desk_flows.py) |
| [`src/desk/objectives.py`](../../src/desk/objectives.py) | 把复合目标拆成可检查的约束，计算剩余目标、汇合建议和可引用证据。无实际文件读写。 | [`parse`](../../src/desk/objectives.py#L43) · [`join_suggestion`](../../src/desk/objectives.py#L262) · [`local_evidence`](../../src/desk/objectives.py#L276)<br>[`test_delivery`](../../tests/test_delivery.py) |
| [`src/desk/intent.py`](../../src/desk/intent.py) | 约束、拒绝、执行前检查、计划差异和结案验证。重点看 finish_issue 与 summary 的返回值。 | [`finish_issue`](../../src/desk/intent.py#L219) · [`summary`](../../src/desk/intent.py#L248)<br>[`test_intent`](../../tests/test_intent.py) |
| [`src/desk/dependencies.py`](../../src/desk/dependencies.py) | 构建任务图，识别阻塞和独立分支，核对多路输入，计算最小重建范围与新旧编号。 | [`repair_graph`](../../src/desk/dependencies.py#L194) · [`join_inputs`](../../src/desk/dependencies.py#L137)<br>[`test_adaptive`](../../tests/test_adaptive.py) |
| [`src/desk/ports.py`](../../src/desk/ports.py) | 把计划编译为带输入输出类型的节点，比较两个计划的依赖变化。用于解释能否衔接。 | [`compile_plan`](../../src/desk/ports.py#L16) · [`diff`](../../src/desk/ports.py#L48)<br>[`test_reconcile`](../../tests/test_reconcile.py) |
| [`src/desk/execution.py`](../../src/desk/execution.py) | 连续生成副本时校验计划快照、逐步执行线性片段。与面板的单步按钮分开追踪。 | [`failure`](../../src/desk/execution.py#L15) · [`prerequisites`](../../src/desk/execution.py#L32)<br>[`test_adaptive`](../../tests/test_adaptive.py) |
| [`src/desk/derived.py`](../../src/desk/derived.py) | 按所有者和修订号管理有限的派生结果，控制复用和失效，不能跳过写入与授权。 | [`Derived`](../../src/desk/derived.py#L8)<br>[`test_reconcile`](../../tests/test_reconcile.py) |
| [`src/desk/revisions.py`](../../src/desk/revisions.py) | 管理单个产物的版本关系和可复用前序，校验指定旧结果是否与新处理兼容。 | [`supports`](../../src/desk/revisions.py#L15) · [`version`](../../src/desk/revisions.py#L23) |
| [`src/desk/delivery.py`](../../src/desk/delivery.py) | 按时间找文件、版本比较、PDF 压缩、命名副本、校验 ZIP 等任务适配器。 | [`register`](../../src/desk/delivery.py#L178) · [`dated_find`](../../src/desk/delivery.py#L20) |
| [`src/desk/reconcile.py`](../../src/desk/reconcile.py) | 用导出的单表 HTML、两份本地表格与通知做交叉核对；检查来源摘要及旧回执能否复用。 | [`run`](../../src/desk/reconcile.py#L148) · [`digest`](../../src/desk/reconcile.py#L15)<br>[`test_reconcile`](../../tests/test_reconcile.py) |
| [`src/desk/alignment.py`](../../src/desk/alignment.py) | 按指定列进行全外连接，对齐两边数据并暴露冲突，不擅自覆盖字段。 | [`align`](../../src/desk/alignment.py#L12) |
| [`src/desk/rehearsal.py`](../../src/desk/rehearsal.py) | 在临时数据上演练七条链路。先读 joined_repair 看正文、表格、清单及局部重建。 | [`joined_repair`](../../src/desk/rehearsal.py#L134) · [`run`](../../src/desk/rehearsal.py#L198)<br>[`test_rehearsal`](../../tests/test_rehearsal.py) |
| [`src/desk/selfcheck.py`](../../src/desk/selfcheck.py) | 已安装桌面副本的显式自检。使用临时夹具，可选 UI 检查；不能证明真实云端已连通。 | [`check_ui`](../../src/desk/selfcheck.py#L17) · [`check`](../../src/desk/selfcheck.py#L45)<br>[`test_readiness`](../../tests/test_readiness.py) |
| [`src/desk/capabilities.py`](../../src/desk/capabilities.py) | 检查本机可用依赖和能力，返回缺项。诊断时不自动联网安装。 | [`effect`](../../src/desk/capabilities.py#L24) · [`card`](../../src/desk/capabilities.py#L31) |
| [`src/desk/team.py`](../../src/desk/team.py) | 组织单轮领域提案与合并；参与规划的角色得不到桌面执行权限。 | [`briefs`](../../src/desk/team.py#L11) · [`collaborate`](../../src/desk/team.py#L41)<br>[`test_adaptive`](../../tests/test_adaptive.py) |
| [`src/desk/patterns.py`](../../src/desk/patterns.py) | 从成功历史序列发现可复用流程，比较、组合、排序和试运行。保留结构而非旧授权。 | [`signature`](../../src/desk/patterns.py#L14) · [`observations`](../../src/desk/patterns.py#L18)<br>[`test_patterns`](../../tests/test_patterns.py) |
| [`src/desk/studio.py`](../../src/desk/studio.py) | 流程编辑、纠错规则、评测和新手操作的界面。实际路由或执行问题继续追 flows 与 execution。 | [`open_panel`](../../src/desk/studio.py#L305) · [`Studio`](../../src/desk/studio.py#L15)<br>[`test_rehearsal`](../../tests/test_rehearsal.py) |
| [`src/desk/projects.py`](../../src/desk/projects.py) | 项目工作空间保存任务与资料引用。恢复项目时重新解析引用并重新申请操作范围。 | [`open_panel`](../../src/desk/projects.py#L197) · [`Projects`](../../src/desk/projects.py#L33)<br>[`test_desk_context`](../../tests/test_desk_context.py) |
| [`src/desk/context.py`](../../src/desk/context.py) | 从已有回执或用户指定目录归纳活动、时间和文件来源线索，供搜索和接续使用。 | [`open_panel`](../../src/desk/context.py#L182) · [`Desk`](../../src/desk/context.py#L91)<br>[`test_desk_context`](../../tests/test_desk_context.py) |
| [`src/desk/awareness.py`](../../src/desk/awareness.py) | 按限定范围进行短时桌面、目录等观察，计算变化；注意采样数据的隐私边界。 | [`Observation`](../../src/desk/awareness.py#L70) · [`visible`](../../src/desk/awareness.py#L21)<br>[`test_awareness`](../../tests/test_awareness.py) |
| [`src/desk/brief.py`](../../src/desk/brief.py) | 从本地课程、提醒和活动记录生成待办建议，供用户查看和延后。 | [`Suggestion`](../../src/desk/brief.py#L13) · [`course_items`](../../src/desk/brief.py#L20)<br>[`test_brief`](../../tests/test_brief.py) |
| [`src/desk/rules.py`](../../src/desk/rules.py) | 持久提醒与条件规则。用户允许观察信号，不代表允许自动执行后续动作。 | [`Rules`](../../src/desk/rules.py#L39) · [`observe`](../../src/desk/rules.py#L16)<br>[`test_desk_rules`](../../tests/test_desk_rules.py) |
| [`src/desk/proactive.py`](../../src/desk/proactive.py) | 应用运行期间调度观察、呈现提醒、时间线和记忆建议。查规则保存请转 rules。 | [`open_panel`](../../src/desk/proactive.py#L253) · [`Agenda`](../../src/desk/proactive.py#L84)<br>[`test_desk_rules`](../../tests/test_desk_rules.py) |
| [`src/desk/hub.py`](../../src/desk/hub.py) | 网页摘录、资料版本库、日历、换机任务和恢复工作现场的界面入口。 | [`open_panel`](../../src/desk/hub.py#L327) · [`Hub`](../../src/desk/hub.py#L27)<br>[`test_desk_hub`](../../tests/test_desk_hub.py) |
| [`src/desk/bridge.py`](../../src/desk/bridge.py) | 为网页资料、表单草稿、索引、日历交换和可携带任务卡执行数据转换。 | [`pages`](../../src/desk/bridge.py#L20) · [`fill`](../../src/desk/bridge.py#L39)<br>[`test_desk_hub`](../../tests/test_desk_hub.py) |
| [`src/desk/daily.py`](../../src/desk/daily.py) | 处理剪贴板、截图文字、常用文件加工及交付包交互。查底层算法转 materials。 | [`open_panel`](../../src/desk/daily.py#L148) · [`Daily`](../../src/desk/daily.py#L14) |
| [`src/desk/materials.py`](../../src/desk/materials.py) | 解析材料要求、检查必需项、生成压缩包，并处理命名、照片、压缩与打印等纯数据操作。 | [`requirements`](../../src/desk/materials.py#L17) · [`require_materials`](../../src/desk/materials.py#L25)<br>[`test_desk_materials`](../../tests/test_desk_materials.py) |
| [`src/desk/sight.py`](../../src/desk/sight.py) | 用户主动选图、框选和指向的视觉帮助。模型回答供展示，不直接产生点击授权。 | [`open_panel`](../../src/desk/sight.py#L309) · [`Sight`](../../src/desk/sight.py#L81)<br>[`test_desk_sight`](../../tests/test_desk_sight.py) |
| [`src/desk/system_lab.py`](../../src/desk/system_lab.py) | 资源对照、故障复现、开发环境和配置迁移的交互界面；取样和比较转 telemetry。 | [`open_panel`](../../src/desk/system_lab.py#L148) · [`Lab`](../../src/desk/system_lab.py#L15) |
| [`src/desk/telemetry.py`](../../src/desk/telemetry.py) | 采集有限指标，计算变化与关联，解析网络记录和依赖信息。导入数据不作为程序运行。 | [`sample`](../../src/desk/telemetry.py#L13) · [`describe`](../../src/desk/telemetry.py#L56)<br>[`test_desk_system_lab`](../../tests/test_desk_system_lab.py) |
