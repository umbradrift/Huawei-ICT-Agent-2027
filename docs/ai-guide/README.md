# 智能工作台｜给第一次接手仓库的 AI

这是一个 Windows 桌面任务助手。用户用中文说明目标，系统把目标拆成可核对的步骤。用户决定处理哪些本机资料、批准什么操作。助手执行后保存结果，结案前还会检查引用的交付物。如果某个副本变了，系统可以找出受影响的下游结果，征得同意后局部重建。

**先读这页，再根据任务选一张表。** 若只负责录制或初赛提交，直接使用[队员收尾指导书](../submission/START-HERE.md)和[交接包](../submission/ICT-Preliminary-Handoff.zip)。无需部署新服务或修改源码。

## 先确认拿到的版本

目标仓库为 `umbradrift/Huawei-ICT-Agent-2027`，比赛适配线是 [agentarts-adaptation](https://github.com/umbradrift/Huawei-ICT-Agent-2027/tree/agentarts-adaptation)。不要假设默认分支 main 已包含适配代码。以下命令只读，在仓库根目录运行。

```bash
git status --short --branch
git rev-parse HEAD
git log -5 --oneline
git ls-files docs/ai-guide docs/submission
```

若只有 ZIP，先辨别内容。源码根目录能找到 `src`、`scripts`、`tests` 和 `Install-Windows.cmd`。队内交接包只有比赛材料与样本。运行时打包出的 planner.zip 仅含规划服务和构建文件。三者用途不同。不要在错误的包里从头重写缺失模块。

| 版本标记 | 说明 |
|---|---|
| [c0b5a23](https://github.com/umbradrift/Huawei-ICT-Agent-2027/tree/c0b5a23b18b4f5182d05523c62414b4987e664c9) | 初赛材料引用的适配代码版本。 |
| 1e0572c | 在适配线上加入队员交接包。 |
| c38d802 | 加入人类队员的收尾说明。本指南逐一核对的是这个快照中原有的 420 个 Git 文件，不统计虚拟环境、忽略文件或本指南自身。 |
| v4 / v2 / G | 分别是既有联调所用的云端发布版本、客户端通信协议、规划状态序列化布局。它们都不是 Git 提交号。 |

开始修改前读[仓库协作约定](../../AGENTS.md)。用户的当前任务决定本轮范围。老 README 里“待部署”、早期适配任务书和历史模型配置对应不同阶段。判断代码行为查当前函数与测试，陈述联调历史查带日期的记录，判断服务今天是否正常需要当次证据。不要把计划书当成功日志。

## 一张导航表

| 你要回答什么 | 打开哪一页 |
|---|---|
| 如何理解任务中心、规划、工具选择、审批、工作空间和交付 | [01 核心文件，52 个](01-core.md) |
| 首页在哪里，怎样查文件管理、记忆、截图、浏览器、系统、游戏等专项代码 | [02 桌面层，66 个](02-desktop.md) |
| 如何读 companion、everyday、mods、study、system_tools | [03 领域子包，50 个](03-specialists.md) |
| 修复后的行为由哪份测试覆盖 | [04 测试，65 个测试文件及 1 个占位文件](04-tests.md) |
| 如何区分安装、依赖、实验、镜像与辅助脚本 | [05 根目录与构建，31 个](05-build.md) |
| 哪些文档是需求、设计、历史、生成物或初赛资料 | [06 文档及材料，64 个](06-docs.md) |
| 游戏手册如何组织，某款游戏在哪 | [07 知识库，91 个](07-manuals.md) |
| 只知道按钮名称或工具 ID，要找到真正处理代码 | [08 全部 149 个工具的落点](08-tools.md) |
| 怎么查故障、改一个工具、选验证命令、交代剩余问题 | [09 实操手册](09-playbook.md) |

前七张表每个原文件只占一个主条目。后两页分别按工具和任务查找。列出的源码行号是阅读起点，代码变化后按函数名定位。上下文很小时先搜工具 ID，再读对应函数、调用者和一个测试。

## 第一次只追一个目标

用“提取网页正文再生成校验清单”贯穿全程。这里的输入是用户保存的 UTF-8 HTML 文件。没有必要打开真实网站，也不需要用模型去计算文件指纹。

1. **找到用户从哪里进来。** [安装脚本](../../scripts/install_desktop.py#L91)写出的启动器运行 `pythonw -m src.game_capture_app`。[main](../../src/game_capture_app.py#L598) 创建桌面环境，`CaptureApp` 装配工作台、截图、聊天和窗口。文件名保留了早期的游戏截图用途。点[首页创建任务](../../src/desk/dashboard.py#L139)会把输入交给 [TaskCenter](../../src/assistant/panel.py#L78)。
2. **找到目标存在哪里。** [Session.create](../../src/assistant/tasks.py#L95) 建立任务，初始状态为 `ready`，结果和队列都为空。[Journal.save](../../src/assistant/tasks.py#L59) 持久化状态，并用修订号阻止旧窗口覆盖新版本。
3. **分清谁在做计划。** 直接点“本机拆解或重排”进入 [local_plan](../../src/assistant/panel.py#L450)。点“AI 规划或总结”进入 [think](../../src/assistant/panel.py#L586)，先执行 [route](../../src/desk/flows.py#L16)。即使按钮写着 AI，本机优先、明确离线或禁止联网等条件仍会改变路线。
4. **找到工具说明和执行函数。** [build](../../src/assistant/builtin.py#L119) 建目录。[exchange.register](../../src/assistant/exchange.py#L353) 注册 `page_text` 和 `manifest`。[Catalog](../../src/assistant/catalog.py#L66) 分开保存说明与本机回调。[Session.plan](../../src/assistant/tasks.py#L169) 检查计划，成功后写入 `queue`，进入 `review`。到这里还没有生成文件。
5. **看第一次批准。** [TaskCenter.context](../../src/assistant/panel.py#L672) 让用户选网页、输出父目录并确认。[execute](../../src/assistant/panel.py#L838) 消费 [Approval](../../src/assistant/approval.py)，然后交给 [Session.perform](../../src/assistant/tasks.py#L370)。它先领取步骤并记下 `running`，再通过 `Catalog.execute` 调用处理器。
6. **看第一次产出。** [exchange.page](../../src/assistant/exchange.py#L188) 提取静态正文。[outputs.publish](../../src/assistant/outputs.py#L50) 建专属目录并生成回执。成功后 [record](../../src/assistant/tasks.py#L515) 写入结果 #1。队列仍有下一步，所以回到 `review`。
7. **看下游怎么读上游。** 第二步引用 #1。用户重新批准后，客户端按原回执[重新读取并核验文件](../../src/assistant/outputs.py#L105)。[manifest 分支](../../src/assistant/exchange.py#L306) 写出 SHA-256、字节数、文件名。成功后得到 #2；队列空时一般回到 `ready`，等待核对或进一步规划。
8. **确认怎样才叫完成。** [Session.decide](../../src/assistant/tasks.py#L234) 处理 `finish`，核对证据编号，再由 [finish_issue](../../src/desk/intent.py#L219) 检查目标和证据。通过才进入 `done`。也可由用户点[核对目标](../../src/assistant/panel.py#L406)走本机复核。指纹一致只能说明文件仍与生成记录一致，日期内容是否正确由人判断。

### 读懂一份计划

这是一份说明结构的示例。真实模型路线需要先让两项工具说明进入本轮可见范围，且计划必须通过本机检查。

```json
{
  "action": "plan",
  "steps": [
    {"tool": "page_text", "args": {}, "source": 0, "why": "从用户选择的本地网页提取正文"},
    {"tool": "manifest", "args": {}, "source": 1, "why": "为第一步产生的正文生成校验清单"}
  ]
}
```

- `Tool.source` 是输入方式的字符串，例如 `convert`。计划中的 `source` 是整数。0 表示不引用已有结果，1 表示当前任务的结果 #1。任务已有历史时不能永远写 1。
- `args` 是工具声明的公开参数。文件选择、目录、窗口绑定和批准来自本机的 `Context`，不能靠模型在参数里拼一个路径来绕过。
- `results` 是执行历史，`queue` 是待办。多路合并时，`Context.sources` 和结果的 `sources` 保存多个父项。结案回复的 `evidence` 会成为已完成任务的 `refs`。两者的顺序和用途可能不同。

## 为什么正文变化后，表格可以留下

先看 [joined_repair](../../src/desk/rehearsal.py#L134)。它用临时网页演练依赖关系。比赛包里的八组实验用了更具体的 15 日和 16 日样本，两者验证同一类机制，正文样本并不相同。

| 阶段 | 正文 | 表格 | 清单 |
|---|---|---|---|
| 两步平台任务 | #1 | 无此步骤 | #2，引用 #1 |
| 独立的三步本机任务 | #1 | #2 | #3，依次引用 #1、#2 |
| 本机任务只改了正文后 | 从原网页重建 #4 | 核验通过，保留 #2 | 重建 #5，输入顺序为 #4、#2 |

[repair_graph](../../src/desk/dependencies.py#L194) 沿着变化的父项寻找受影响的下游。清单即使字节没变，也引用了旧正文。独立表格不依赖正文。它计算草稿，用户确认后才执行。新结果通过 `replaces` 指向旧编号，旧记录保留。

**不要把合并的输入顺序和最终证据顺序混在一起。** 新清单的输入为 `[4, 2]`，最终核验的证据为 `[2, 4, 5]`。若错误地复用旧正文或连表格也重新生成，应检查 [join_suggestion](../../src/desk/objectives.py)、`repair_links`、`repair_origins` 和 [test_adaptive](../../tests/test_adaptive.py)。

## 怎样读懂任务状态

| 状态 | 当前含义 | 接下来查哪里 |
|---|---|---|
| ready | 可规划或核对，可能已有部分成果 | 看 results、retry_tail、目标缺项 |
| review | 有计划待核对 | 看 queue 首项、输入和预览 |
| running | 已领取，也可能上次中断 | 先查任务修订号、pending、staged 和现有文件，避免重复执行 |
| verify | 需要人工复核效果 | 查 handoff、recover_output、reconcile；没有核实前不记作成功 |
| ask | 需要补充，或结案证据不足 | 读 question 和目标缺项，再补充或调整 |
| paused | 主动暂停、预算、停滞或请求异常 | 看 error 和最近事件，确认允许后再恢复 |
| done / cancelled | 任务终态 | 按 refs、answer、历史与实际文件回查，不直接重新执行 |

单条结果有自己的 `status`。代码只把 `ok` 和 `confirmed` 视为完成候选。工具成功、队列耗尽、用户批准、任务完成是四件不同的事。

## 云端、桌面和模型分别做什么

| 路径 | 入口与职责 |
|---|---|
| offline | `desk/planning.py::propose` 根据本机规则与目标产生候选；仍需要桌面授权。 |
| direct | 桌面通过 `model_endpoint.py` 直接请求已配置模型。不能据此证明经过 AgentArts。 |
| agentarts | [planner_call](../../src/assistant/panel.py#L325) 通过 [Runtime](../../src/assistant/runtime.py#L124) 访问托管入口，服务端 [create_app](../../src/assistant/runtime.py#L96) 接收请求，[decide](../../src/assistant/runtime.py#L68) 调用配置的模型，返回一轮决策。 |
| tokyo_homestay | [workflow.py](../../src/assistant/workflow.py) 是独立低代码工作流工具。它不是上述三条线路的默认规划器，也不参与正文示例。 |

**读通信时按这个顺序。** [payload](../../src/assistant/tasks.py#L121) 筛选目标、说明和结果摘要；[protocol](../../src/assistant/protocol.py) 定义 `search` 找卡片、`expand` 看说明、`plan` 提步骤、`ask` 追问、`finish` 引用结果。再看 [运行时](../../src/assistant/runtime.py) 的 v1 和 v2。v2 额外携带 revision、layout 和 call_id，响应需匹配原请求。运行时自检成功只证明相应探测通过，不代表模型已完成任务。

[规划镜像打包](../../scripts/package_planner.py)只列入五个项目源文件：`src/assistant` 下的 `__init__.py`、`runtime.py`、`protocol.py`、`meter.py`，以及 `src/model_endpoint.py`。另放检查脚本、依赖和 Dockerfile。若云端文件新增一个导入，必须确认该文件也进入镜像且无桌面依赖。完整仓库能运行不代表隔离镜像能导入。

既有联调材料记录了运行时 v4 使用外部 DeepSeek 的 deepseek-flash。该记录不能证明现在的在线状态、账号可用性或模型配置。普通读代码与离线测试无需任何密钥。

## 需要长期记忆或优化成本时

- **个人记忆。** [MemoryStore](../../src/memory_workflow.py) 保存详细内容与向量，普通检索先按内容召回。[标题筛选](../../src/memory_selection.py) 允许看候选标题、按 ID 展开、跳过和不选。关联检索默认 hybrid，按当前实现，将锚点详细向量和标题向量分别与候选内容向量计算相似度，按 0.6 与 0.4 组合，排除锚点本身。
- **个人经验。** [memory_history](../../src/memory_history.py) 管版本和反馈，[recall.Index](../../src/assistant/recall.py) 查本机候选，[knowledge](../../src/assistant/knowledge.py) 供人审核。任务日志、个人记忆与授权凭证彼此不同。不要通过历史记录恢复以前的许可。
- **减少调用。** 先查 [flows.route 和 first_manuals](../../src/desk/flows.py)，确认本地能否处理，或是否能预载最多两项明确的说明。常规规划一次给 1–4 步，Session.think 一轮最多循环 10 次，遇到预算或重复检索可以提前停止。多轮决策与成功任务数不是同一指标。
- **缓存与计量。** [meter.encode](../../src/assistant/meter.py) 的布局 G 按固定字段顺序紧凑编码。公共前缀长度只反映序列化相似度。实际命中需模型返回用量，未知值不能记作零。[budget](../../src/assistant/budget.py) 处理本地预留，费用单位为微元。[Derived](../../src/desk/derived.py) 是本机派生数据复用，不能当成供应商的提示缓存。

## 读完后的自检

先回答五个问题，再打开[实操手册](09-playbook.md)。不知道就回到相应函数，不凭名称猜测。

1. 为什么按钮写着 AI，却可能没有云端调用？看 route 和当前任务设置。
2. 如何证明一个工具真的做了事？区分面板交接、单步状态、输出回执和最终证据。
3. 文件名和字节数相同，如何发现变化？重读内容并核验回执中的 SHA-256。
4. 云端是否可以直接控制用户电脑？当前规划服务返回结构化决策，本机负责选择目标、确认和执行。
5. 为什么不能把 149 项都称为自动完成的工具？目录中的 78 项会交给专项窗口，后续动作需要独立核对。

如果对话上下文即将耗尽，在交给下一个 AI 时只传当前目标、分支与提交、已读函数、改动文件、验证结果、未验证边界和下一步。不要把全库源码、完整运行日志或私人数据塞进下一轮。
