# 给 Gemini / Antigravity 的智果适配任务

## 可以直接发送的任务说明

> 请接手仓库 `umbradrift/Huawei-ICT-Agent-2027` 的最新 main，记录实际提交 SHA。项目是 Windows 桌面助手，目标是让华为云 AgentArts（智果）承担核心规划。先阅读 AGENTS.md、docs/submission/README.md、本文件和 docs/submission/planner-examples.json。保留现有本机执行、审批、恢复和证据核验，用最小变更适配实际工作空间。先复现离线检查，再将控制台所见与下方协议逐项比对。确认所选区域、应用类型、运行时地址、鉴权、请求与响应包装、模型和费用边界。凭据仅通过安全配置注入，任何真实资源创建、对外发布和付费操作按用户授权范围进行。不要上传桌面数据库、用户文件或完整工具执行器。平台能力未知时列出差异，不要猜测接口。完成后提供脱敏的版本与验证记录，区分已实现、已部署、已实测和待确认。

## 适配目标与依据（2026-12-14）

**优先交付一个由 AgentArts 高代码运行时托管的 Python 规划智能体，采用 HTTP 入站，与现有 Windows 客户端协作。** 这是按仓库结构选择的实现方案。下述技术文档说明平台能力，不能单独证明参赛资格。开始前对照本队报名页的赛题二要求与材料模板。

| 方案 | 用途与取舍 | 官方依据 |
| --- | --- | --- |
| 高代码自有镜像，首选 | 保留现有 Dockerfile 和 Python 入口。构建规划镜像、推送 SWR、在运行时选择对应架构和版本。桌面传输优先沿用 API Key、HTTPS 和原 JSON | [托管方式比较](https://support.huaweicloud.com/qs-agentarts/agentarts_04_0004.html) · [控制台部署](https://support.huaweicloud.com/highcode-agentarts/agentarts_10_031.html) |
| SDK Toolkit，等价部署途径 | 在工作空间支持且有构建环境时使用自研代码部署。检查生成的启动入口、镜像和依赖，避免覆盖本项目打包文件 | [SDK 应用框架](https://support.huaweicloud.com/highcode-agentarts/agentarts_10_038.html) · [SDK 部署](https://support.huaweicloud.com/highcode-agentarts/agentarts_10_030.html) |
| 智果工作流，备选或补充 | 若本队模板明确要求低代码资产，或账户只能使用低代码，优先编排目标理解、工具选择和结构化决策。使用工作流实际发布的 API 与认证方式。高代码和低代码也可通过 API 相互调用 | [发布工作流](https://support.huaweicloud.com/lowcode-agentarts/agentarts_05_0053.html) · [工作流调用](https://support.huaweicloud.com/lowcode-agentarts/agentarts_05_0055.html) · [组合使用](https://support.huaweicloud.com/agentarts_faq/agentarts_09_0038.html) |
| MCP 服务 | 当智能体本身要供其他模型作为工具使用时再考虑。当前桌面请求规划决定，先用 HTTP 足够。不要把 148 个有本机授权边界的入口批量暴露到公网 | [HTTP 入站及协议选择](https://support.huaweicloud.com/highcode-agentarts/agentarts_10_070.html) |

### 最容易踩坑的地方

- [调用智能体](https://support.huaweicloud.com/highcode-agentarts/agentarts_10_066.html)允许应用自定义请求体。官方示例中的 message 字段可以换成当前的 version 和 state。先复用现有约定。若工作空间选择 IAM，现有 Bearer 客户端不能直接使用，需单独做签名适配。将网关认证与模型提供方认证分开。
- HTTP 入站文档给出 ARM64，控制台部署文档也列了 x86。优先按目标区域能选择的架构构建，支持时选 Linux ARM64，核对镜像清单和监听端口。运行时需能出站访问文本模型。当前演示不要求开启文件上传下载。
- 使用 SDK Toolkit 前先确认 SWR 组织和权限。SDK 部署文档指出基础版 SWR 对 OCI 镜像格式有限制。若构建机使用较新 Docker，提前核对镜像格式。
- [会话操作](https://support.huaweicloud.com/highcode-agentarts/agentarts_10_228.html)描述了同一会话标识与运行环境关联的机制。会话标识不能替代本机历史、记忆和审批。任务恢复时仍以桌面日志为准。
- 当前代码的联调基线是 `539ba2b3c4a1566085267081f6c66b68badbff0b`。建议新建 `agentarts-adaptation` 分支，按功能提交并推回 GitHub，发 PR 供核对。不要强推主分支。仓库公开只解决读取问题，推回仍需写权限。

### 赛题与交付

[华为 ICT 人才培养赛题二入口](https://www.sina.cn/news/detail/5361590368731334.html)对应基于华为云 AgentArts 平台设计和应用智能体。[12 月 8 日初赛提交提醒](https://m.weibo.cn/2/detail/5373776814410049)和[赛事报名入口](https://e.huawei.com/cn/talent/ict-academy/#/ict-contest?compId=85132018)供队伍核对。[北京工业大学校赛通知](https://cs.bjut.edu.cn/info/1076/4323.htm)列出了附件 2 赛题汇总和附件 3-2 赛题二作品信息收集表，只能作为参考。此次未取得本队正式模板或确认平台资产导出格式。不要把本仓库的协议样例、源码压缩包或高校校赛表格当成全国统一模板。

为便于交付，建议保留智果侧设计、应用版本、部署记录和脱敏运行轨迹，并用同一任务关联桌面批准、结果文件与核验记录。技术方案、源码、短演示和本队上传页所需文件分别准备，截止时刻、格式、命名和大小以本队实际页面为准。

## 接手前先定位

| 任务 | 读取位置 |
| --- | --- |
| 产品、演示和限制 | [项目说明](README.md)、[验收记录](verification.md) |
| 注册工具、参数和输出 | [工具目录](catalog.md)、[Tool.manual 与 validate](../../src/assistant/catalog.py)、[注册入口](../../src/assistant/builtin.py) |
| 智果侧应用及桌面传输 | [runtime.py](../../src/assistant/runtime.py) 中的 create_app、decide、Runtime |
| 规划指令、动作校验 | [protocol.py](../../src/assistant/protocol.py) 中的 PROMPT 与 validate |
| 模型客户端、序列化和计量 | [model_endpoint.py](../../src/model_endpoint.py)、[meter.py](../../src/assistant/meter.py) |
| 桌面交互、授权及本机执行 | [panel.py](../../src/assistant/panel.py) 中的 think、planner_call、team、context、execute，以及 [tasks.py](../../src/assistant/tasks.py) 中的 payload、think、decide、validate_plan、perform、record |
| 打包、演练和历史调查 | [打包脚本](../../scripts/package_planner.py)、[离线契约校验](../../scripts/check_handoff.py)、[接入笔记](../agentarts.md)、[联调清单](../agentarts-handoff.md) |

## 先选择适配路径

仓库已经实现一次请求返回一个规划决定的 Python 服务。优先核对当前工作空间能否运行这份服务。原生 SDK 与容器可用时，保留桌面与应用间的协议，仅适配网关、模型和运行时要求。

若只能用平台编排，可在智果中配置以下处理顺序。以真实平台节点能力为准，下面是逻辑职责。

1. 接收并解包请求，保留版本、会话和请求编号。将 probe 分流至回显，避免调用模型。
2. 校验 state 的字段、类型和数量。不要把上游提供的额外字段拼入系统指令。
3. 使用仓库中的 PROMPT 作为系统指令，把序列化的 state 作为用户消息。目录检索由桌面执行，云端只选择当前可见工具。
4. 调用一个明确配置的文本模型。解析单个 JSON 对象，验证动作和参数。需要更多工具资料时返回 search 或 expand。下一轮输入由桌面重新构造。
5. 按原版本封装响应。模型失败时返回可识别的失败结果，禁止伪造成功、静默改用其他供应商或重复提交具有副作用的操作。

如果平台要求用低代码应用字段或流式响应，在受控适配层做字段映射或组装。桌面侧始终接收一项结构化决策。只有规划服务参与的真实任务才能作为云端运行证据。本机离线演练和脚本替身请单独标注。

## 已实现的服务合同

以下均来自仓库源码。需在实际控制台确认支持程度。

| 配置 | 当前实现 |
| --- | --- |
| 云端进程 | `python -m src.assistant.runtime`，Python 3.12 slim 容器，`agentarts-sdk==0.1.13`，Dockerfile 暴露 8080 |
| 服务路由 | 镜像内检查脚本预期 `GET /ping` 和 `POST /invocations`。网关外部调用地址另行获取 |
| 桌面连接 | `ICT_PLANNER=agentarts`、`AGENTARTS_RUNTIME_ENDPOINT`、`AGENTARTS_RUNTIME_API_KEY` |
| 现有客户端 URL 约束 | HTTPS 完整地址，路径 `/runtimes/<名称>/invocations`，可选 `?endpoint=<版本或别名>`。若控制台提供其他路径，先确认服务类型再调整 Runtime.checked |
| HTTP | JSON POST，Authorization 使用 Bearer，`X-Hw-Agentarts-Session-Id` 使用任务随机编号。拒绝重定向，超时 60 秒，响应最多 65,536 字节。服务应用依赖平台侧入站访问控制 |
| 云端文本模型 | `ICT_CHAT_BASE_URL`、`ICT_CHAT_MODEL`、`ICT_CHAT_API_KEY`，客户端在基址后追加 `/chat/completions`，读取 choices[0].message.content。若使用其他协议，在模型适配层转换 |
| 桌面直连模式 | `ICT_PLANNER=direct` 使用桌面对话端点。仅作为明确选择的独立模式。云端失败时不会自动切换 |
| 版本 | 默认 v1。桌面设置 `ICT_AGENTARTS_V2=1` 后先协商 v2，`ICT_PLANNER_LAYOUT=A` 或 `G` 选择布局。v1 不返回模型用量，保持 A |

### 请求与响应

[完整的机器可读报文](planner-examples.json)由注册表、任务摘要和模拟决策生成。文件包含两组 request / response。示例 call_id 为占位值，实际请求使用新的 32 位十六进制随机标识。

- v1 请求含 version、state。响应含 version、decision。
- v2 请求增加 revision、layout、call_id。响应需回显 revision 和 call_id，另含 usage 的 input、output、hit、quality。未报告的数值保留 null，不推测命中或费用。
- 探测请求只含 version 和 probe。响应回显 version 和 echo，v2 另外按序返回 features 数组 usage、layout、revision。探测通过不能证明模型可用。
- state 包括 goal、notes、hints、denied、error、query、group、page、groups、cards、more、manuals、results。上限为八张卡片、六份工具说明、三条引用记忆、四十条结果，普通序列化后的摘要最多 256 KiB。
- results 只包含 id、tool、status、fact、metrics、at、file_count。不能把原始路径、批准凭据、回执目录或桌面执行对象加入协议。自由文字需在发送前人工核对。

| action | 模型要返回的其他字段 | 由桌面端完成 |
| --- | --- | --- |
| search | query、group、page | 在本地检索工具，页码从 0 开始 |
| expand | ids | 展开当前页一至四项说明 |
| plan | steps | 每次一至四步。每步只有 tool、args、source、why，先校验再进入待审 |
| ask | question | 向本人索取缺失决定，不索取凭据 |
| finish | answer、evidence | 要求真实结果编号。证据不完整时继续补充或修复 |

source 为 0 表示本次需在本机绑定输入。正整数表示同一任务中已有或本计划前序的结果编号。多路汇合仍使用 source=0，由桌面根据目标建议来源，再由用户核对，不能给云端协议擅加 sources 字段。模型输出的 why 不构成执行许可。拒绝记录和目标限制必须在桌面重新校验。

## 离线准备与真实验证的分界

在项目根目录、已安装桌面依赖的 Python 环境中执行以下命令。输出压缩包须使用新路径。

~~~bash
git rev-parse HEAD
python -m scripts.check_handoff
python -m src.desk.rehearsal
python scripts/package_planner.py planner.zip
~~~

源包仅有 Dockerfile、requirements.txt、check_planner.py 和五个 Python 源文件。源包是镜像构建上下文，不是可直接导入任意低代码平台的工作流文件。解压后从 Dockerfile 所在目录构建。镜像结构、SDK 版本、架构、区域、镜像仓库和运行时授权以实际控制台为准。桌面应用不需要安装云端 SDK。

本轮没有执行真实 API 验收。后续获得相应授权后，建议按以下顺序记录证据。

1. 记录基线 SHA、源包摘要、区域和实际运行时类型。先检查 SDK 进程内模拟模型，再确认镜像启动、监听和健康状态。
2. 确认网关入站鉴权、路径与响应包装。运行协议探测，再用无隐私内容执行一项真实规划。分别标注协议连通和模型可用。
3. 选择智果运行时，用临时文件测试「提取网页正文再生成校验清单」。保留脱敏的请求标识、模型决定、桌面核对和最终文件摘要。若本机规则直接生成了计划，该次不计入云端验证。
4. 覆盖拒绝、缺输入、过期回复、模型不可用和交付物变更。任务应暂停、追问或重新核对。记录版本回退方法。
5. 在 `docs/progress.md` 追加实际结论。不要在提交材料里用预期调用次数代替控制台指标，也不要将仅探测成功写成完整平台适配完成。

## 建议返回给项目负责人的记录

| 字段 | 填写内容 |
| --- | --- |
| 基线与变更 | Git SHA、修改的适配层、源包摘要 |
| 云端配置 | 区域、应用类型、运行时版本、模型名称、鉴权方式，不填密钥 |
| 实际通过项 | 模型调用、审批、结果交接和验证各自的脱敏证据 |
| 阻塞与未测 | 控制台限制、剩余场景、是否需要重新部署 |
| 可复现演示 | 样例、操作路径、成功标志和回退版本 |
