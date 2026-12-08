# 开发环境

## 仓库布局与启动

| 路径 | 用途 |
| --- | --- |
| `AGENTS.md` | 产品决策、实现和验收的协作规范 |
| `docs/` | 赛事调查、选题、需求、环境与进度 |
| `scripts/setup.sh` | 检查基础工具。Debian／Ubuntu 上可用 `--install-missing` 按需安装缺失的 Git 或 curl |
| `scripts/doctor.sh` | 诊断系统、CPU、内存、磁盘、工具和网络。加 `--offline` 跳过网络检查 |
| `src/`、`tests/` | 选题确定后存放源码与测试 |
| `.env.example` | AgentArts 配置字段示例，凭据值留空 |

从仓库根目录运行：

```bash
bash scripts/setup.sh
bash scripts/doctor.sh
```

初始化脚本可重复运行。基础工具齐全时无需下载和管理员权限。诊断脚本以 Git 工作区、Git 和 curl 为基础检查，另行报告可选工具、端点及 Git origin 的可达性。若诊断存在网络告警，结合输出判断所选任务是否可执行。

## 创建可重复使用的 Codex Cloud 环境

1. 在已登录的 ChatGPT 网页或桌面端打开 **Settings → Codex Cloud → Environments**。选择 **Create environment**，或打开已有的竞赛环境进行编辑。
2. 在仓库选择器选中 `umbradrift/Huawei-ICT-Agent-2027`。缺少仓库时，根据页面提示连接 GitHub，并在 GitHub 授权页面检查该仓库是否包含在授权范围内。
3. 点击 **Get started**。让 Codex 在仓库根目录把 `bash scripts/setup.sh` 设为 **Install script**，执行 `bash scripts/doctor.sh` 验证。当前没有要启动的业务服务。
4. 使用受限公网访问。在需要拉依赖时启用 **Package managers**。在实际接入 AgentArts 时，将控制台提供的区域 API 主机加入 **Additional allowed domains**，按需添加官方文档或 SDK 下载域名。保存后重跑诊断。允许列表可解决环境策略拦截，目标站点返回 403 时还需检查站点和区域访问条件。
5. 核对报告后点击 **Publish** 或 **Republish**。从新任务验证仓库已经检出，且 `git ls-remote --exit-code origin HEAD` 可读。在手机 Codex 的云端环境选择器选中已发布的环境，后续工作通过 Git 同步。

当前检查发生在独立 Work Linux 会话。GitHub 连接器与未来任务虚拟机的 Git 凭据分别验证。已发布的环境可复用准备好的文件和工具。选定技术栈后将依赖写入清单和锁文件，安装工作记入 Install script，再发布更新。[Codex Cloud 官方指南](https://learn.chatgpt.com/docs/environments/cloud-environments)

## 环境变量与密钥

- 配置示例放在 `.env.example`。`AGENTARTS_REGION`、`AGENTARTS_RUNTIME_ENDPOINT` 是项目预留字段。对应组件实现时再定义读取行为。初始化脚本不加载 dotenv 文件。
- 本地使用系统凭据管理器或被忽略的 `.env.local`，CI 使用 GitHub Actions Secrets，Codex Cloud 使用环境配置或 Personal vault。限定到项目、部署任务与必要权限。
- 如果 SDK 需要读取明文来本地计算 AK/SK 签名，用授权任务可读取的受保护环境变量。Codex Cloud 的 HTTP Secrets 用于指定 HTTPS 域名上的代理替换，适合由服务直接接收的头部凭据，无法代替本地签名需要的原始密钥。
- `HUAWEICLOUD_SDK_AK` 与 `HUAWEICLOUD_SDK_SK` 只应出现在获准部署或调用的云端执行环境。桌面分发包通过经鉴权的服务调用智能体。模板、提交、日志、导出和演示材料不得携带实际凭据。
- 使用独立的 IAM 身份，按需开通所选路径所需权限。提交前检查暂存区。发现凭据曾被提交时，先撤销或轮换对应密钥，再清理暴露来源。

## 云端 Linux 与 Windows 协作

| 验证目标 | 执行位置 | 当前状态 |
| --- | --- | --- |
| 共享业务逻辑、API 契约、权限交互与失败路径 | 云端 Linux，用隔离接口和模拟实现 | 方案已记录，具体测试随选题增加 |
| Windows 目标文件交叉编译 | Linux 可按选型使用 MinGW-w64、Go 的 `GOOS=windows` 配合纯 Go 编译，部分 .NET 项目可设 `EnableWindowsTargeting` | 已用 GNU Binutils 生成并识别 x64 PE32+ 控制台探针。完整 SDK、GUI、安装包与 Windows 运行仍未验证 |
| Windows 原生构建、安装包、非交互测试 | 选型后使用 GitHub 托管 `windows-latest` runner，产物附到 Actions | 未配置运行作业。使用前核对私有仓库 Actions 配额并选择合适的 runner 镜像 |
| UI Automation、前台输入焦点、UAC、屏幕抓取、托盘、多显示器、安装和卸载 | 带交互会话的真实 Windows 或 Windows VM，必要时验证目标硬件 | 待真实 Windows 验证。Wine 或无交互 runner 的结果只能覆盖其实际执行的场景 |

后续 Windows 入口调用平台适配层，共享逻辑在 Linux 通过模拟适配层自动化验收。交付时在 `docs/progress.md` 记录模拟验证、原生 Windows 构建及交互验收结果。Windows 本地按同一 Git 分支或提交检出，按选型安装对应 SDK。文件路径、换行、权限和 Unicode 用 Windows 测试覆盖，Shell 脚本使用 WSL 或 Git Bash。云端一般任务和托管 Windows CI 可在个人电脑关机时运行。

[GitHub 托管运行器](https://docs.github.com/en/actions/how-tos/write-workflows/choose-where-workflows-run/choose-the-runner-for-a-job) · [.NET Windows 目标文档](https://learn.microsoft.com/en-us/dotnet/core/tools/sdk-errors/netsdk1100) · [Go 目标平台](https://go.dev/doc/install/source#environment)
