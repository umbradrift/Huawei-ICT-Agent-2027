# 领域工具包（50 个文件）

[返回 AI 入口](README.md) · [工具 ID 反查](08-tools.md)

各子目录的 `__init__.py` 可能包含入口定义。打开专项面板后，要继续找真实业务处理函数。

第三列给出建议阅读的定义，以及一份静态扫描到直接导入该模块的测试（若有）。导入关系只用于定位，不能证明所有分支都经过验证。行号对应 c38d802，后续移动时按符号名搜索。

## src/companion

| 文件 | 职责与使用时机 | 建议入口 |
|---|---|---|
| [`src/companion/__init__.py`](../../src/companion/__init__.py) | 分别注册游戏与跨任务工作流入口，匹配聊天关键词。查看 GAMES 和 AGENT。 | [`requested`](../../src/companion/__init__.py#L31) |
| [`src/companion/agent_panel.py`](../../src/companion/agent_panel.py) | 跨任务协作、复用、学习和工作现场管理的桌面面板。 | [`AgentPanel`](../../src/companion/agent_panel.py#L12)<br>[`test_companion_agent`](../../tests/test_companion_agent.py) |
| [`src/companion/base.py`](../../src/companion/base.py) | 专项面板共用的输入选择、记录读取和交付结果展示逻辑。 | [`Center`](../../src/companion/base.py#L12) |
| [`src/companion/environment.py`](../../src/companion/environment.py) | 保存工作区窗口布局、进行用户选择的环境对照，恢复时重新识别现场。 | [`collect`](../../src/companion/environment.py#L10) · [`topology`](../../src/companion/environment.py#L26)<br>[`test_companion_agent`](../../tests/test_companion_agent.py) |
| [`src/companion/game_panel.py`](../../src/companion/game_panel.py) | 游戏配置、录像、数据、迁移等面板的 UI 分发。 | [`GamePanel`](../../src/companion/game_panel.py#L17)<br>[`test_game_workflows`](../../tests/test_game_workflows.py) |
| [`src/companion/games.py`](../../src/companion/games.py) | 离线解析游戏配置和硬件情况，对比图形档案与异常线索。 | [`settings`](../../src/companion/games.py#L36) · [`inspect_folder`](../../src/companion/games.py#L64)<br>[`test_game_workflows`](../../tests/test_game_workflows.py) |
| [`src/companion/learning.py`](../../src/companion/learning.py) | 依据用户指定的前后控件快照学习演示，形成可复核的步骤。 | [`Learning`](../../src/companion/learning.py#L31) · [`choices`](../../src/companion/learning.py#L12)<br>[`test_companion_agent`](../../tests/test_companion_agent.py) |
| [`src/companion/news.py`](../../src/companion/news.py) | 检查游戏手册时效，按审阅流程处理增量更新。 | [`online`](../../src/companion/news.py#L12) · [`newest`](../../src/companion/news.py#L20)<br>[`test_game_workflows`](../../tests/test_game_workflows.py) |
| [`src/companion/records.py`](../../src/companion/records.py) | 用户显式保存的本地记录与修订检查，查记录过期和删除冲突。 | [`Records`](../../src/companion/records.py#L8)<br>[`test_brief`](../../tests/test_brief.py) |
| [`src/companion/replay.py`](../../src/companion/replay.py) | 抽样本机录像、处理用户选择的片段并汇总比赛数据。 | [`identity`](../../src/companion/replay.py#L20) · [`render`](../../src/companion/replay.py#L26)<br>[`test_game_workflows`](../../tests/test_game_workflows.py) |
| [`src/companion/transfer.py`](../../src/companion/transfer.py) | 游戏文件迁移预览及复制，保留原文件和启动器状态。 | [`Move`](../../src/companion/transfer.py#L18) · [`prepare`](../../src/companion/transfer.py#L33)<br>[`test_game_workflows`](../../tests/test_game_workflows.py) |
| [`src/companion/workflows.py`](../../src/companion/workflows.py) | 可复用工作流、草稿交接和 word_bundle 摘录，保存结构与公开参数。 | [`bundle`](../../src/companion/workflows.py#L13) · [`recipe`](../../src/companion/workflows.py#L41)<br>[`test_companion_agent`](../../tests/test_companion_agent.py) |

## src/everyday

| 文件 | 职责与使用时机 | 建议入口 |
|---|---|---|
| [`src/everyday/__init__.py`](../../src/everyday/__init__.py) | 标识日常工具包。实际入口在 panels 及桌面宿主。 | 看文件顶层定义 |
| [`src/everyday/checkup.py`](../../src/everyday/checkup.py) | 整机体检取数与历史指标对照。checkup 也直接注册到任务工具目录。 | [`checkup`](../../src/everyday/checkup.py#L13)<br>[`test_everyday`](../../tests/test_everyday.py) |
| [`src/everyday/devices.py`](../../src/everyday/devices.py) | 按需读取设备、屏幕与音量信息，并在界面线程处理交互。 | [`Mode`](../../src/everyday/devices.py#L48) · [`Screen`](../../src/everyday/devices.py#L72)<br>[`test_everyday`](../../tests/test_everyday.py) |
| [`src/everyday/downloads.py`](../../src/everyday/downloads.py) | 用户启动的下载队列，管理分块、续传与版本匹配。 | [`Downloads`](../../src/everyday/downloads.py#L39) · [`category`](../../src/everyday/downloads.py#L19)<br>[`test_desk_hub`](../../tests/test_desk_hub.py) |
| [`src/everyday/panels.py`](../../src/everyday/panels.py) | 日常工具的界面、自然语言快捷入口及用户授权处理。 | [`requested`](../../src/everyday/panels.py#L23) · [`Panel`](../../src/everyday/panels.py#L47)<br>[`test_everyday`](../../tests/test_everyday.py) |
| [`src/everyday/recovery.py`](../../src/everyday/recovery.py) | 在限定目录查找应用数据并实施可恢复移动，便于找回误放内容。 | [`Move`](../../src/everyday/recovery.py#L102) · [`Shelter`](../../src/everyday/recovery.py#L117)<br>[`test_everyday`](../../tests/test_everyday.py) |
| [`src/everyday/software.py`](../../src/everyday/software.py) | 面向日常维护的软件帮助和安装前检查，隔开搜索结果与实际执行。 | [`guide`](../../src/everyday/software.py#L39) · [`tutorial`](../../src/everyday/software.py#L57)<br>[`test_everyday`](../../tests/test_everyday.py) |

## src/study

| 文件 | 职责与使用时机 | 建议入口 |
|---|---|---|
| [`src/study/__init__.py`](../../src/study/__init__.py) | 学习办公工具名称、标签及自然语言匹配，衔接专项面板。 | [`requested`](../../src/study/__init__.py#L31) |
| [`src/study/batch.py`](../../src/study/batch.py) | 同格式文件的批处理，先在内存准备，再作为一组核验并发布。 | [`convert`](../../src/study/batch.py#L15)<br>[`test_study`](../../tests/test_study.py) |
| [`src/study/communication.py`](../../src/study/communication.py) | 用户录音、离线转写、邮件草稿和翻译审核。生成草稿不代表已发送。 | [`PlainHTML`](../../src/study/communication.py#L115) · [`Mail`](../../src/study/communication.py#L137)<br>[`test_study`](../../tests/test_study.py) |
| [`src/study/library.py`](../../src/study/library.py) | 从用户选择的学习资料生成快照，课程截止日期经独立确认。 | [`Library`](../../src/study/library.py#L47) · [`deadlines`](../../src/study/library.py#L13)<br>[`test_brief`](../../tests/test_brief.py) |
| [`src/study/office.py`](../../src/study/office.py) | 办公文档与数据转换的纯处理逻辑，不将输入文件作为可执行模板。 | [`guard`](../../src/study/office.py#L20) · [`read_text`](../../src/study/office.py#L35)<br>[`test_study`](../../tests/test_study.py) |
| [`src/study/panel.py`](../../src/study/panel.py) | 学习办公窗口的权限、文件选择、工具分派与结果确认。 | [`StudyPanel`](../../src/study/panel.py#L41)<br>[`test_study`](../../tests/test_study.py) |
| [`src/study/pdf.py`](../../src/study/pdf.py) | 按从 1 开始的页码选页、检索文本层和显式本机 OCR。 | [`selection`](../../src/study/pdf.py#L14) · [`recognize`](../../src/study/pdf.py#L31)<br>[`test_study`](../../tests/test_study.py) |

## src/system_tools

| 文件 | 职责与使用时机 | 建议入口 |
|---|---|---|
| [`src/system_tools/__init__.py`](../../src/system_tools/__init__.py) | 系统工具目录和聊天快捷匹配，导入时不触发设备操作。 | [`requested`](../../src/system_tools/__init__.py#L32) |
| [`src/system_tools/diagnose.py`](../../src/system_tools/diagnose.py) | 将不同 Windows 探针结果规整为可比较的诊断读数。 | [`number`](../../src/system_tools/diagnose.py#L27) · [`startup_items`](../../src/system_tools/diagnose.py#L31)<br>[`test_system_tools`](../../tests/test_system_tools.py) |
| [`src/system_tools/environment.py`](../../src/system_tools/environment.py) | 检查开发环境和路径顺序，限制环境变更范围，不启动发现的可执行文件。 | [`UserPath`](../../src/system_tools/environment.py#L92) · [`Edit`](../../src/system_tools/environment.py#L120)<br>[`test_system_tools`](../../tests/test_system_tools.py) |
| [`src/system_tools/locks.py`](../../src/system_tools/locks.py) | 对单个指定文件查询占用程序，使用 Windows Restart Manager。 | [`Process`](../../src/system_tools/locks.py#L13) · [`Info`](../../src/system_tools/locks.py#L17)<br>[`test_system_tools`](../../tests/test_system_tools.py) |
| [`src/system_tools/panel.py`](../../src/system_tools/panel.py) | 系统类任务面板，向用户显示证据并交接给受限修改或系统界面。 | [`SystemPanel`](../../src/system_tools/panel.py#L38)<br>[`test_system_tools`](../../tests/test_system_tools.py) |
| [`src/system_tools/queries.py`](../../src/system_tools/queries.py) | 供 windows_diagnostics.powershell 使用的固定本机查询定义。 | 看文件顶层定义 |
| [`src/system_tools/report.py`](../../src/system_tools/report.py) | 解释可能不完整的系统读数，区分缺失信息和真实变化。 | [`Entry`](../../src/system_tools/report.py#L10) · [`Report`](../../src/system_tools/report.py#L25)<br>[`test_system_tools`](../../tests/test_system_tools.py) |
| [`src/system_tools/snapshot.py`](../../src/system_tools/snapshot.py) | 生成去除路径、原始设备标识、命令行等内容的比较快照。 | [`Snapshots`](../../src/system_tools/snapshot.py#L32) · [`apps`](../../src/system_tools/snapshot.py#L14)<br>[`test_system_tools`](../../tests/test_system_tools.py) |
| [`src/system_tools/thermal.py`](../../src/system_tools/thermal.py) | 同设备与相似负载条件下短时采样，对比温度与时钟读数。 | [`frame`](../../src/system_tools/thermal.py#L13) · [`analyze`](../../src/system_tools/thermal.py#L28)<br>[`test_system_tools`](../../tests/test_system_tools.py) |

## src/mods

| 文件 | 职责与使用时机 | 建议入口 |
|---|---|---|
| [`src/mods/adapt.py`](../../src/mods/adapt.py) | 未知游戏的隔离资料调研与数据型适配规则建议，需复核后使用。 | [`propose`](../../src/mods/adapt.py#L24) · [`validate`](../../src/mods/adapt.py#L43)<br>[`test_mod_quick`](../../tests/test_mod_quick.py) |
| [`src/mods/agent.py`](../../src/mods/agent.py) | 模组请求的有限规划循环。检查提案和目标，安装与启动不由模型自行批准。 | [`Planner`](../../src/mods/agent.py#L31) · [`page`](../../src/mods/agent.py#L25)<br>[`test_mod_agent`](../../tests/test_mod_agent.py) |
| [`src/mods/batch.py`](../../src/mods/batch.py) | 多游戏、多来源的批量计划，准备阶段不部署。 | [`Batch`](../../src/mods/batch.py#L69) · [`discover_external`](../../src/mods/batch.py#L13)<br>[`test_mod_quick`](../../tests/test_mod_quick.py) |
| [`src/mods/catalog.py`](../../src/mods/catalog.py) | Modrinth 项目、版本与受核验文件的受限客户端。 | [`Release`](../../src/mods/catalog.py#L21) · [`Catalog`](../../src/mods/catalog.py#L32)<br>[`test_mod_agent`](../../tests/test_mod_agent.py) |
| [`src/mods/deploy.py`](../../src/mods/deploy.py) | 由宿主执行文件部署事务。授权、复核和失败回退都在实际写入边界检查。 | [`Deployment`](../../src/mods/deploy.py#L67) · [`relative`](../../src/mods/deploy.py#L16) |
| [`src/mods/diagnostics.py`](../../src/mods/diagnostics.py) | 把运行结果提炼为结构化诊断信息，保留本机原始信息边界。 | [`report`](../../src/mods/diagnostics.py#L11) · [`observe`](../../src/mods/diagnostics.py#L41)<br>[`test_mod_agent`](../../tests/test_mod_agent.py) |
| [`src/mods/fabric.py`](../../src/mods/fabric.py) | 离线核验 Fabric 元数据与客户端兼容性，不加载代码。 | [`version`](../../src/mods/fabric.py#L10) · [`matches`](../../src/mods/fabric.py#L37)<br>[`test_mod_agent`](../../tests/test_mod_agent.py) |
| [`src/mods/layouts.py`](../../src/mods/layouts.py) | 按宿主指定的目标根解析压缩包布局，限制条目和路径。 | [`identify`](../../src/mods/layouts.py#L31) · [`unpack`](../../src/mods/layouts.py#L39)<br>[`test_mod_quick`](../../tests/test_mod_quick.py) |
| [`src/mods/pack.py`](../../src/mods/pack.py) | 处理受限 Modrinth 整合包元数据交换，避免将条目直接解压到磁盘。 | [`dependencies`](../../src/mods/pack.py#L12) · [`export_pack`](../../src/mods/pack.py#L16)<br>[`test_mod_agent`](../../tests/test_mod_agent.py) |
| [`src/mods/prism.py`](../../src/mods/prism.py) | 创建独立 Prism 实例；原有实例和存档不作为写入目标。 | [`Snapshot`](../../src/mods/prism.py#L47) · [`GameAdapter`](../../src/mods/prism.py#L55)<br>[`test_mod_agent`](../../tests/test_mod_agent.py) |
| [`src/mods/quick.py`](../../src/mods/quick.py) | 聊天和多游戏批量面板共用的受限操作入口，串起预览、确认、执行。 | [`Tools`](../../src/mods/quick.py#L42) · [`split_projects`](../../src/mods/quick.py#L19)<br>[`test_mod_quick`](../../tests/test_mod_quick.py) |
| [`src/mods/solver.py`](../../src/mods/solver.py) | 按固定项目与版本标识做有限回溯，解决依赖与版本冲突。 | [`Conflict`](../../src/mods/solver.py#L5) · [`Budget`](../../src/mods/solver.py#L10)<br>[`test_mod_agent`](../../tests/test_mod_agent.py) |
| [`src/mods/sources.py`](../../src/mods/sources.py) | 访问预定义公开来源，约束下载目标与重定向。 | [`Thunderstore`](../../src/mods/sources.py#L54) · [`request`](../../src/mods/sources.py#L19)<br>[`test_mod_quick`](../../tests/test_mod_quick.py) |
| [`src/mods/task.py`](../../src/mods/task.py) | 保存单项模组任务的事务状态，区分提案、用户批准和部署。 | [`Journal`](../../src/mods/task.py#L34) · [`ModTask`](../../src/mods/task.py#L70)<br>[`test_mod_agent`](../../tests/test_mod_agent.py) |
| [`src/mods/r2rules.json`](../../src/mods/r2rules.json) | 已生成的离线模组文件布局规则表，更新时核对导入脚本和上游许可。 |  |
