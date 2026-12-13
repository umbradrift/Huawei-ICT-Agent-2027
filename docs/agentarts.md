# AgentArts 技术接入

平台能力核验日期 2026-12-08。参赛规则见 [competition.md](competition.md)。

| 接入方式 | 官方路径 | 项目验证条件 |
| --- | --- | --- |
| 低代码 | 控制台创建单智能体或工作流，调试后提交版本，部署为 API 服务。由渠道管理查看接口地址、参数和鉴权。平台支持自定义前端集成。 | 公测及服务开通后验证工作流或应用端到端，使用所选区域和环境显示的 API。 [低代码 API 发布](https://support.huaweicloud.com/lowcode-agentarts/agentarts_05_0031.html) |
| 高代码 SDK | 官方 Python 包 `agentarts-sdk`，可与 LangChain、LangGraph、Google ADK 或自研代码搭配。官方部署流程使用 Python 3.10+、Docker 18.06+、SWR 及 AgentArts 授权。CLI 提供 `agentarts init`、`agentarts config`、`agentarts launch` 和 `agentarts invoke`。 | 本次从 PyPI 下载并检查了 `agentarts-sdk` 0.1.13 的 wheel，元数据要求 Python 3.10+。未安装 SDK 或其依赖。选定路径后在隔离环境锁定版本。当前任务无 Docker，`launch` 需可运行 Docker 的执行器和有权限的华为云账号。 [SDK 介绍](https://support.huaweicloud.com/highcode-agentarts/agentarts_10_037.html) · [SDK 部署流程](https://support.huaweicloud.com/highcode-agentarts/agentarts_10_030.html) |
| 自有镜像 | 在兼容的执行器构建镜像，推送到华为云容器镜像服务 SWR，再在 **托管与运行 → 智能体运行时 → 创建** 选择镜像、监听端口、路由及入站鉴权。 | 官方 SDK 指南建议 Ubuntu 22.04 ARM64 构建。控制台文档的镜像注意事项与配置表对架构的描述有差异。优先验证 ARM64，最终以账号所在区域支持的镜像架构为准。当前 Linux x86_64 环境尚未验证镜像构建和部署。 [控制台部署](https://support.huaweicloud.com/highcode-agentarts/agentarts_10_031.html) |
| API 调用 | 高代码运行时有运行时调用接口，例如 `/runtimes/{runtime_name}/invocations`，可按控制台配置使用 IAM 等鉴权。低代码发布地址以渠道管理展示为准，另有独立的 AgentArts 开放 API 参考。 | 先读取控制台显示的 Endpoint、网络范围、鉴权方式和版本。接入后验证一次真实鉴权调用，并记录脱敏后的状态、响应及追踪信息。 [运行时调用](https://support.huaweicloud.com/highcode-agentarts/agentarts_10_066.html) · [AgentArts API 参考](https://support.huaweicloud.com/api-agentarts/) · [认证鉴权](https://support.huaweicloud.com/highcode-agentarts/agentarts_10_047.html) |

## 账号侧准备

1. 登录华为云并完成实名认证。若已参赛，核对学校或组委会指定的学生认证、资源券和公测流程。
2. 从 [官方开通指南](https://support.huaweicloud.com/qs-agentarts/agentarts_04_0000.html) 进入 AgentArts 控制台。若尚无公测资格，使用 **立即申请**，填写信息并阅读公测协议后自行提交。批准后到 **资源与订阅** 确认体验版状态为 **生效中**。
3. 选定部署路径后，在控制台 **授权管理** 评估并仅开通所需服务。例如高代码打包部署用 SWR，部分预置模型/API 调用用 MaaS。服务开通和调用可能涉及按需费用，先确认比赛资源与计费范围。
4. 需要用 SDK 时，按 IAM 指南为项目分配凭据，通过授权任务的秘密配置注入。按 [环境文档](environment.md#环境变量与密钥) 管理凭据。现阶段业务和模型尚未确定，可以先完成资格与资源检查。

本次通过官方文档研究 SDK 和 API。当前工作环境直连华为云产品页、控制台及 SDK 文档探针返回 HTTP 403。实际华为云账户、公测资格、区域 Endpoint、认证和部署均未验证。

## 任务规划运行时

2026-12-12 已提供高代码入口 `src/assistant/runtime.py`。使用 [SDK 应用框架](https://support.huaweicloud.com/highcode-agentarts/agentarts_10_038.html) 注册一次规划决策。桌面调用遵循[运行时接口](https://support.huaweicloud.com/highcode-agentarts/agentarts_10_066.html) 的 API Key 入站方式。现阶段不支持 IAM 签名或 OAuth 自动换令牌。

### 本机复现

在单独的 Python 环境、仓库根目录执行以下命令。

```bash
python -m pip install -r requirements-agentarts.txt
python -m unittest discover -s tests -p test_assistant_runtime.py
```

验证使用真实 agentarts-sdk 0.1.13 创建应用，由 Starlette TestClient 在进程内向 `/invocations` 提交协议 v1 请求，模型输出用测试替身。另用模拟 HTTP 传输检查桌面请求头、版本、错误与越权动作拒绝。无需云端凭据。该测试不覆盖公网、网关、云端计费或真实模型质量。

### 分端配置

1. 规划服务进程使用 `ICT_CHAT_BASE_URL`、`ICT_CHAT_MODEL`、`ICT_CHAT_API_KEY` 配置兼容的聊天模型。启动命令为 `python -m src.assistant.runtime`。仅在有入站访问控制的环境运行，SDK 应用本身不实现云网关鉴权。部署前排除本机数据库、环境文件、密钥和个人数据。
2. 桌面进程设置 `ICT_PLANNER=agentarts`、控制台给出的完整 HTTPS 调用地址 `AGENTARTS_RUNTIME_ENDPOINT` 和 `AGENTARTS_RUNTIME_API_KEY`。地址路径形如 `/runtimes/{runtime_name}/invocations`，可选参数为 `endpoint`。请求使用 Bearer 鉴权，并将随机任务编号放入 `X-Hw-Agentarts-Session-Id`。不要把服务端模型密钥作为运行时调用密钥。
3. 桌面端发送经用户预览的任务摘要和动态工具说明。规划服务只返回一个决定。原始文件、系统执行器和实际批准留在本机。客户端对返回结构、工具、参数和依赖重新校验。选择运行时后，失败会暂停，不会自动换其他供应方重发。恢复直接模式可设置 `ICT_PLANNER=direct`。
4. 真实验收时用无隐私的测试任务走完检索、展开、规划、用户核对和总结。确认鉴权失败时暂停，拒绝过的操作不会被再次规划。记录区域、运行时版本和脱敏结果。当前因缺少授权的云运行时与真实模型配置，尚未执行此步。

### 准备规划服务源包

从仓库根目录执行 `python scripts/package_planner.py planner.zip`。脚本只打包规划所需的源码白名单、依赖和 Dockerfile，输出 SHA-256 摘要。目标文件须尚不存在。本机任务、模型凭据和个人资料不随包发送。容器入口为 `python -m src.assistant.runtime`。

部署前仍需构建镜像、配置运行时和密钥，按上面的分端流程验证。可从「智能工作台」→「模型与管理」测试连接，再用无隐私的示例任务验收多领域建议和用户审批。源包生成与真实云端部署分开记录。
