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
