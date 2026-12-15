# AI 接手实操手册

[回到总入口](README.md) · [按工具 ID 查实现](08-tools.md) · [按测试文件查范围](04-tests.md)

## 可直接发给下一位 AI

> 从 umbradrift/Huawei-ICT-Agent-2027 的 agentarts-adaptation 分支接手。先读 AGENTS.md 和 docs/ai-guide/README.md，回报你实际看到的分支、提交号和任务范围。用一条具体输入追踪到入口函数、计划、审批、处理器和结果。只读本任务需要的索引页，查清代码后再下结论。只要求理解时不要改代码。需要修复时先复现，再做最小改动并运行相关测试。不得把本机回放、静态检查、平台自检和真实任务联调混写。无需为熟悉项目而请求密钥、部署云服务或触碰用户数据。最终说明你改了什么、怎么验证、什么还没验证。

如果你只能读取网页，先看 [01 核心文件](01-core.md) 里对应的 GitHub 链接。看不到文件就明确缺哪一个，不要把文件名推断成已读源码。若要继续任务，先在上面这段后面附上用户本轮的具体目标。

## A. 先用最小成本确认环境

在源码根目录执行。只有比赛材料 ZIP 时，回到[适配分支](https://github.com/umbradrift/Huawei-ICT-Agent-2027/tree/agentarts-adaptation)取源码。已存在有本地改动的工作目录时，先保留改动，可在另一个空目录单独检出。

```bash
git status --short --branch
git rev-parse HEAD
python --version
python -c "from src.assistant.builtin import build; c=build(); print(len(c.tools)); print(c.tools['page_text'])"
```

在文档基线中应看到 149 项和 page_text 的声明。这个命令只构建目录，不会向模型发送任务。缺 Python 包时，先确认当前解释器路径及依赖清单。Linux 上若缺 tkinter，导入某些窗口会失败。不要靠删除导入或屏蔽测试来制造通过。

| 环境 | 能验证什么 | 常见误会 |
|---|---|---|
| 已装依赖的离线 Python 环境 | 规则规划、临时文件、协议示例、合成回放、单元测试 | 只看到协议回复不能证明已经调用云模型 |
| 真实 Windows 桌面 | Tk 窗口、文件选择、原生输入、窗口绑定、安装副本 | 改了仓库文件不一定改变已经安装的版本 |
| AgentArts 实例与获授权客户端 | 特定版本的服务、鉴权、规划与结案 | 运行时正常和协议探测成功还不够，需要对应请求和产物 |

Windows 安装使用带 Tk 的 64 位 Python 3.11+。双击根目录 Install-Windows.cmd 会安装依赖并生成独立版本，先确认确实需要安装。已有客户端可检查 `%LOCALAPPDATA%\ICTAgentDesktop\Launch.cmd` 指向的版本。开发环境可从源码根目录用 `python -m src.game_capture_app` 启动，需 Windows 和对应依赖。

桌面版常见数据目录是 `%LOCALAPPDATA%\ICTAgent`。截图入口使用 game-captures.sqlite3，任务中心使用 assistant-tasks.sqlite3，记忆默认使用 memory.sqlite3，也可由 ICT_MEMORY_DB 指定。区分安装目录与个人数据目录。错版、重开或安装问题都不应先删除用户数据库。

## B. 逐层查问题

先写下“用户输入、预期行为、实际行为、最早出现差异的步骤”。例如正文已经生成但清单拒绝引用，先查交接与回执，不要一开始就改云端提示词。

| 症状 | 最短检查顺序 | 首选回归文件 |
|---|---|---|
| 点击创建任务无反应 | Dashboard.create，TaskCenter 初始化，Session.create，Journal.save；区分首页“创建任务”和窗口内“新建任务” | test_desk_control.py、test_assistant_tasks.py |
| 找不到某工具 | 先查 build().tools，再查 Catalog.search、分组、关键词、可见卡片、拒绝列表和展开说明 | test_desk_planning.py、test_assistant_tasks.py |
| AI 按钮没有云端记录 | 查 flows.route、当前任务的 route、本机优先、禁止联网、已有结果和 ICT_PLANNER | test_inference.py、test_desk_flows.py |
| 运行时可连接却无有效决策 | 分开检查端点探测、v2 协商、服务端模型、结构化回复和 revision、call_id 是否匹配 | test_assistant_runtime.py、test_planner_roundtrip.py |
| 代码中存在工具，模型计划却被拒 | 核对当前已展开的 manual、参数名称和类型、source、上游输出格式、拒绝与重复步骤 | test_assistant_tasks.py、test_intent.py |
| 只打开了一个新窗口 | 看 Tool.mode 是否为 panel，再查 Session.handoff 与 CaptureApp.open_task_panel。结果核对前可能停在 verify | test_assistant_tasks.py |
| 提取网页得到空结果 | 分清静态 HTML 与浏览器动态页面。检查文件编码、大小和实际正文，不能假设会运行页面脚本 | test_exchange.py、test_browser_task.py |
| 成功后无法结案 | 检查 refs、finish_issue、evidence_issue、verified_files 和目标缺项，不要删除校验 | test_intent.py、test_adaptive.py |
| 合并清单引用错版 | 查 source、sources、join_suggestion、repair_links 和 replaces。上游顺序与最终引用编号分开核对 | test_adaptive.py、test_revisions.py |
| 中断后发现输出目录已经存在 | 查 claim、pending、staged、token 与 recover_output。确认它是原步骤的完整输出后才考虑恢复 | test_task_continuity.py、test_delivery.py |
| 重开后原来选中的搜索结果无法继续 | 搜索候选和本机能力可能只活在旧进程。读 expired_searches 和 refresh_searches，重新选取并核对 | test_assistant_files.py、test_task_continuity.py |
| 窗口提示任务已在别处推进 | Journal.save 按 id 和 rev 条件更新。重新读取最新版本再决定，不强行改 rev | test_assistant_tasks.py、test_rehearsal.py |
| 记忆相关性差 | 先分清普通召回、关联召回、经验索引和标题选择。检查嵌入模型标识、可用版本、筛选与过期 | test_memory_workflow.py、test_memory_selection.py、test_recall.py |
| 模型调用增多、缓存量不明 | 分开看路由选择、预载、循环次数、meter.normalize 和预算预留；不要用字节比例替代真实命中 | test_inference.py、test_meter.py |
| 安装后表现与仓库不同 | 定位启动器实际版本、安装白名单、依赖与可选组件，先复现再考虑更新安装副本 | test_desk_control.py、test_readiness.py |

## C. 直接做一次离线阅读实验

选一个已经有依赖的 Python 环境。把下面内容存到项目根目录之外的临时文件，或逐句放进从仓库根目录启动的 Python 交互环境。代码只写临时目录，不需要云端配置。

```python
from pathlib import Path
from tempfile import TemporaryDirectory
from src.assistant.builtin import build
from src.assistant.tasks import Journal, Session
from src.desk.planning import propose

with TemporaryDirectory() as directory:
    journal = Journal(Path(directory) / "tutorial.sqlite3")
    task = Session.create(journal, build(), "提取网页正文再生成校验清单")
    plan = propose(task)
    print("规划前", task.s["state"], task.s["results"])
    print([(step["tool"], step["source"]) for step in plan])
    assert [(step["tool"], step["source"]) for step in plan] == [
        ("page_text", 0), ("manifest", 1)
    ]
    task.plan(plan)
    assert task.s["state"] == "review" and not task.s["results"]
    print("计划已保存，尚未执行", task.s["state"])
```

这段示例只到 review。接下来执行下方命令看临时文件上的完整演练。若再看源码，先在 [rehearsal.py](../../src/desk/rehearsal.py) 中找 joined_repair，再对照 [tasks.py](../../src/assistant/tasks.py) 的 perform 和 record。测试夹具直接提供受控输入，产品界面仍要经过授权。

```bash
python -m src.desk.rehearsal
python -m scripts.check_handoff
python -m unittest discover -s tests -p "test_adaptive.py" -v
```

## D. 修改功能时，按影响范围选择路径

### 情形 1：只想让一句中文更容易匹配

先在 `src/desk/planning.py` 看 propose 的分支。静态文档类请求继续看 `src/assistant/exchange.py` 的 CUES、requests 和 suggest。若用户要求“只提取正文，别做清单”，应同时测试肯定和否定两种说法。不要为了提高匹配率把所有含“网页”的任务都发往浏览器。

### 情形 2：需要加一个本地处理工具

1. 用 [工具 ID 表](08-tools.md) 检查是否已有相近能力。只新增确实缺少的部分。
2. 以同类注册模块为例定义 ID、标题、工具组、输入、参数、模式和结果含义。确认模块的 register 已由 builtin.build 调用。不要把函数对象或路径塞进公开说明。
3. 文件变换读 `outputs.inputs` 和 `outputs.publish`。检查大小、格式、输出命名和失败边界。需要串联时审查 OUTPUT_TYPE、compatible、Session.validate 与目标识别逻辑。
4. 若需要用户在单独窗口完成操作，参考 `PANELS` 和 `CaptureApp.open_task_panel`。核对菜单和聊天入口、确认步骤以及用户如何返回结果。
5. 新增正常、拒绝、输入被改动、上游失效和重开后的测试。注册表或协议样例确有变化时，再运行 `python -m scripts.check_handoff --write`，检查生成差异并重新执行只读检查。

### 情形 3：改规划通信或模型选择

先查 `src/assistant/panel.py::planner_call` 和 `src/assistant/runtime.py` 的客户端方法，再看服务端 decide。v1 的最小封装是 version、state。v2 增加 revision、layout、call_id，回复含 decision、usage 以及匹配标识。变更后验证合法请求、畸形字段、错误编号、过期响应和用量未知的路径。

| 位置 | 配置名与用途 |
|---|---|
| 桌面规划选择 | ICT_PLANNER 决定服务，ICT_AGENTARTS_V2 和 ICT_PLANNER_LAYOUT 影响协议与布局。任务局部设置可能先改变路径。 |
| 桌面到托管实例 | AGENTARTS_RUNTIME_ENDPOINT、AGENTARTS_RUNTIME_API_KEY 及其可选请求头配置。只在授权环境中设置。 |
| 规划服务到模型 | ICT_CHAT_BASE_URL、ICT_CHAT_MODEL、ICT_CHAT_API_KEY。直连模式在桌面读取相应模型配置，托管模式由服务端读取。 |
| 可选低代码工具 | AGENTARTS_TOKYO_WORKFLOW 系列由 workflow.py 读取。不要当作通用规划运行时地址。 |

只读代码和离线实验无须提交账号或密码。默认不推镜像、不创建资源、不发送真实用户数据。修改运行时依赖后，确认 [package_planner.py](../../scripts/package_planner.py) 的白名单和依赖清单。桌面新增文件则检查 [install_desktop.py](../../scripts/install_desktop.py) 的 sources。

## E. 如何留下可信的验证结论

在仓库根目录按需运行以下命令。第一组适用于有 Bash 的开发环境。检查现有修改后再决定是否提交，避免把已有未提交工作夹带进去。

```bash
bash scripts/setup.sh
bash scripts/doctor.sh --offline
python -m scripts.check_inference
python -m unittest discover -s tests -v
git diff --check
git status --short
```

本指南编写时，c38d802 在 Linux / Python 3.12.16 上运行了 515 项测试，512 通过，3 跳过。跳过项是一个可选 AgentArts SDK 进程内测试和两个原生 Chromium 测试。内置合成演练 7/7 通过，check_handoff 核对了 149 个工具和 v1、v2 协议。这些数字是历史基线。不要写成“刚才我已经全部测过”。

| 证据 | 可以报告的内容 |
|---|---|
| 源码、注册表或类型检查 | 代码存在，字段、入口或约束已定位 |
| 离线测试和合成回放 | 指定样本及逻辑在当前环境下的结果 |
| Windows 真机 | 实际点击、权限、系统探针和输出文件的观察结果 |
| 有授权的云端联调 | 真实运行版本、对应调用、客户端结果与结案，所有画面须脱敏 |

**结束一轮任务时，把下面七项留给下一个接手者。**

```text
目标和用户明确的限制：
仓库分支、开始提交号、当前提交号：
最早出现差异的输入与现象：
实际阅读的路径、函数、关键状态：
已改文件与改动理由：
已跑命令、通过数、失败数、跳过项、环境：
未验证内容与下一步最小动作：
```

如果只做了阅读，就写“未修改”。如果下一步需要 Windows、平台权限或真实用户选择，指出缺少哪项证据，保留已完成的离线验证。不要在公开记录里粘贴凭据、个人数据、私有日志、完整端点或未脱敏画面。
