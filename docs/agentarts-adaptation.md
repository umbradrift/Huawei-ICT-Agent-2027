# 华为云 AgentArts 平台适配与部署说明（第十一届华为 ICT 大赛创新赛 · 赛题二）

- **适配分支**：`agentarts-adaptation`（保留原始 `main` 分支不动）
- **基线提交**：`e3c9299e87cce39478e12ab121b4cbc0f5706666`
- **核验区域**：华为云 **西南-贵阳一 (`cn-southwest-2`)**（2026-12-14 通过实际控制台只读核验）

---

## 一、华为云控制台实勘结论与差异对齐

| 核验项 | 控制台实际状态（`cn-southwest-2`） | 与原仓库实现的差异及适配处理 |
| --- | --- | --- |
| **智能体运行时（高代码）** | 已开放，当前创建费用显示 **限时免费**；实例规格 `2000mCPU \| 8192MiB`；支持公网/私网出站 | 保留现有高代码 Python 服务 `src/assistant/runtime.py` 与官方 `agentarts-sdk==0.1.13` |
| **镜像架构与仓库** | 同时支持 **ARM** 与 **x86**；SWR 容器镜像服务已就绪（`swr.cn-southwest-2.myhuaweicloud.com`） | 新增双架构构建脚本 `scripts/build_agentarts_image.ps1` / `.sh`，构建前自动关闭 `DOCKER_BUILDKIT` / OCI 媒体类型，兼容 SWR 基础版 |
| **端口与路由** | 默认监听 `8080`；路由模式（严格/前缀）仅支持 `/runtimes/{runtime_name}/invocations` | 与现有 `Dockerfile`（`EXPOSE 8080`）和 `Runtime.checked` 路径正则完全匹配 |
| **入站身份认证** | 支持 IAM、OAuth 2.0、**API Key 认证**（由 DEW 托管）和无认证；**API Key 认证为自定义「API Key 名称（1–64 字符）」+「API Key 值（1–1024 字符）」** | **已适配**：原 `Runtime` 仅硬编码 `Authorization: Bearer <key>`；现新增 `AGENTARTS_RUNTIME_API_KEY_HEADER`（默认 `Authorization` 保持向后兼容，设为如 `X-API-Key` 时直接以自定义 Header 发送），并支持网关单层包装响应解包 |
| **文本模型（MaaS）** | `cn-southwest-2` MaaS 提供 `openPangu-2.1-Pro`（输入 ¥0.80/M、缓存命中 ¥0.016/M）、`DeepSeek-V4.1-Flash-1017`（输入 ¥2.00/M、缓存命中 ¥0.04/M）、`GLM-5.3` 等，均提供 OpenAI 兼容 `/chat/completions` | 完美复用现有 **v2 协议 + Layout G 前缀稳定序列化 + `meter.py` 缓存计量 + 本机优先规划** 推理成本优化；模型凭据仅在控制台「环境变量」注入，不写入镜像或仓库 |
| **低代码工作流（队友既有资产）** | 开发中心 → 智能体管理 → 工作流中已有队友提交的 **「东京民宿助手工作流」**（ID: `2b6f0551-66e6-4708-99c3-564b3192cd3e`，对话型工作流，关联 `东京民宿助手知识库`，输入 `query: String`，输出 `result`） | **已整合为模块**：新增 `src/assistant/workflow.py`，在工具目录注册 `tokyo_homestay`（「东京民宿助手（AgentArts 工作流）」，联网模式需用户确认），形成 **高代码规划运行时 + 低代码领域工作流 + Windows 本机安全执行** 的混合架构，原工作流完整保留不动 |

---

## 二、混合架构总览

```mermaid
flowchart TB
    U["用户中文目标（Windows 桌面工作台）"] --> C["本机任务中心 / 风险控制 / 长期记忆 / 预算计量"]
    C -->|"普通明确任务（本机优先省成本）"| L["本机规则与离线工作流"]
    C -->|"复杂任务规划（HTTPS + API Key + v2 Layout G）"| R["华为云 AgentArts 高代码运行时<br/>src.assistant.runtime (Docker / SWR)"]
    R -->|"OpenAI 兼容 /chat/completions"| M["华为云 MaaS 文本模型<br/>openPangu-2.1-Pro / DeepSeek-V4.1-Flash-1017"]
    R -->|"结构化 JSON 决策（search/expand/plan/ask/finish）"| V["桌面端参数/依赖/拒绝记录二次校验"]
    L --> V
    V --> A["用户逐步确认与输入授权"]
    A -->|"148 项本机工具与专项窗口"| W["Windows 本机适配器与交付指纹核验"]
    A -->|"tokyo_homestay（HTTPS + API Key）"| WF["华为云 AgentArts 低代码工作流<br/>东京民宿助手工作流 + 知识库"]
    W --> E["证据核验 / 局部重建 / 跨任务经验复用"]
    WF --> E
```

---

## 三、部署步骤（SWR + AgentArts 高代码运行时）

> **注意**：当前开发机未安装 Docker，请在装有 Docker 的 Windows/Linux 主机或华为云 ECS（支持 `x86_64` 或 `ARM64`）上执行第 1–2 步。所有密钥均仅通过终端登录态或控制台环境变量注入，**禁止写入 Git 仓库**。

### 1. 构建并推送镜像到华为云 SWR (`cn-southwest-2`)

1. 进入华为云 **容器镜像服务 SWR（西南-贵阳一）**：
   - 在 **组织管理** 创建一个组织（例如 `ict-agent-2027`）；
   - 点击 **登录指令** 获取临时 `docker login` 命令并在构建机执行。
2. 在仓库根目录执行一键打包与构建脚本：
   - **Linux / macOS / 华为云 ECS**：
     ```bash
     bash scripts/build_agentarts_image.sh <你的SWR组织名> v1.0.0 amd64 --push
     # 如使用鲲鹏 ARM64 构建机，将 amd64 改为 arm64
     ```
   - **Windows PowerShell（安装 Docker Desktop 后）**：
     ```powershell
     .\scripts\build_agentarts_image.ps1 -SwrOrg <你的SWR组织名> -Tag v1.0.0 -Arch amd64 -Push
     ```
3. 脚本内部会自动执行：
   - 调用 `scripts/package_planner.py` 仅打包白名单规划服务源码（不含桌面数据库、本地工具与任何密钥）；
   - 在 `Dockerfile` 构建阶段自动运行 `check_planner.py` 完成官方 SDK 离线契约校验；
   - 关闭 OCI 索引格式（`DOCKER_BUILDKIT=0`）以兼容 SWR 基础版。

### 2. 在 AgentArts 控制台创建托管运行时

进入 **AgentArts（西南-贵阳一）→ 托管与运行 → 智能体运行时 → 托管智能体**：
- **名称**：例如 `ict-windows-planner`
- **镜像架构**：与构建时一致（`x86` 或 `ARM`）
- **镜像**：选择刚推送的 `swr.cn-southwest-2.myhuaweicloud.com/<组织>/ict-agent-planner:v1.0.0`
- **入栈协议**：`HTTP`
- **入站身份认证**：选择 **API Key 认证**（记录设置的 **API Key 名称**，例如 `X-API-Key` 或 `Authorization`，以及 **API Key 值**）
- **出网网络配置**：`公网访问`（用于访问华为云 MaaS 模型接口）
- **监听端口**：`8080`
- **路由配置**：`严格匹配`（路径自动为 `/runtimes/{runtime_name}/invocations`）
- **环境变量**（按实际开通的华为云 MaaS 模型填写，切勿写进镜像）：
  - `ICT_CHAT_BASE_URL`：MaaS 在线推理的 OpenAI 兼容基址（不含末尾 `/chat/completions`）
  - `ICT_CHAT_MODEL`：例如 `openPangu-2.1-Pro` 或 `DeepSeek-V4.1-Flash-1017`
  - `ICT_CHAT_API_KEY`：在 MaaS「API Key 管理」创建的密钥
- 核对费用为 **限时免费**（DEW/LTS 等附加项按需评估）后点击 **立即托管**，等待运行时状态变为健康，复制控制台给出的完整 **HTTPS 调用地址**。

### 3. 配置 Windows 客户端连接 AgentArts

在 Windows 客户端运行环境中设置环境变量（参考 `.env.example`，或通过工作台「模型与管理 → 模型连接」配置）：

```powershell
$env:ICT_PLANNER = "agentarts"
$env:AGENTARTS_RUNTIME_ENDPOINT = "https://<控制台给出的域名>/runtimes/ict-windows-planner/invocations"
$env:AGENTARTS_RUNTIME_API_KEY = "<运行时 API Key 值>"
$env:AGENTARTS_RUNTIME_API_KEY_HEADER = "X-API-Key"   # 若控制台 API Key 名称为 Authorization 则可省略
$env:ICT_AGENTARTS_V2 = "1"
$env:ICT_PLANNER_LAYOUT = "G"
```

如需同时启用队友的 **「东京民宿助手工作流」** 模块（在工作流「渠道管理」发布为 API 后填入）：

```powershell
$env:AGENTARTS_TOKYO_WORKFLOW_ENDPOINT = "https://<工作流发布 API 地址>"
$env:AGENTARTS_TOKYO_WORKFLOW_API_KEY = "<工作流 API Key>"
$env:AGENTARTS_TOKYO_WORKFLOW_API_KEY_HEADER = "Authorization"  # 按实际发布渠道调整
$env:AGENTARTS_TOKYO_WORKFLOW_STYLE = "direct"                  # 如接口要求 {"inputs":{"query":...}} 则设为 inputs
```

---

## 四、验证状态区分（严格按事实标注）

| 验证类别 | 状态 | 说明 |
| --- | --- | --- |
| 控制台能力核验（`cn-southwest-2`） | **已实勘** | 确认高代码运行时（ARM/x86、HTTP/MCP、8080、API Key 键值对、限时免费）、SWR、MaaS 模型及已有 `东京民宿助手工作流` |
| 协议契约与源包隔离（`scripts.check_handoff`） | **已通过（离线）** | 149 项工具目录同步一致，v1/v2 报文校验通过，独立源包在隔离无桌面环境下通过复检 |
| 离线演练（`src.desk.rehearsal`） | **已通过（7/7）** | 查找备份还原、空结果、备份变更、用户拒绝、中断并发、模拟规划协议、多路交付重建全部通过 |
| 单元测试（运行时 + 工作流模块） | **已通过（离线）** | 覆盖自定义 API Key Header、网关包装响应解包、工作流调用与脱敏错误提示、v2 `check_summary` 类型兼容（SDK 进程内测试在未装 `agentarts-sdk` 的桌面环境按预期跳过） |
| 真实镜像构建、SWR 推送与云端端到端调用 | **待实测** | 本机无 Docker 且未创建真实云端付费/托管资源；完成上方第三节部署后，需依次记录「运行时自检 probe」「真实模型规划任务」「工作流调用」「拒绝与变更恢复」四项脱敏证据 |

---

## 五、参赛所需平台使用证据清单

完成云端部署与端到端联调后，建议按以下清单保存脱敏截图与日志用于赛题二提交：

1. **AgentArts 高代码运行时详情页**：展示运行时名称、区域（`cn-southwest-2`）、镜像地址（SWR）、健康状态、版本与监听端口（遮挡密钥）。
2. **AgentArts 观测与调用链路**：展示真实任务触发的 `/invocations` 调用记录、耗时与状态码。
3. **AgentArts 低代码工作流页**：展示已提交的「东京民宿助手工作流」编排画布（知识检索 + 大模型节点）及从 Windows 工作台经用户确认调用该工作流的脱敏输出。
4. **Windows 客户端端到端演示录屏**：展示「目标输入 → 预览规划摘要 → 云端 AgentArts 规划决策 → 用户逐步授权执行 → 产物指纹校验与局部重建」，并对比 v2 Layout G 用量统计。
