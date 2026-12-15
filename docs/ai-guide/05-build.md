# 根文件、安装、脚本与实验（31 个文件）

[返回 AI 入口](README.md) · [工具 ID 反查](08-tools.md)

读脚本前区分检查、生成、安装与发布。无需为了学习项目而执行安装、镜像推送或联网脚本。

## 项目根目录

| 文件 | 职责与使用时机 | 建议入口 |
|---|---|---|
| [`.env.example`](../../.env.example) | 联调所需的变量名和配置范例，按角色区分桌面、运行时和可选服务。不得复制为公开的真实配置。 |  |
| [`.gitattributes`](../../.gitattributes) | 规定 shell 脚本的 LF 换行，使脚本能跨平台检出。 |  |
| [`.gitignore`](../../.gitignore) | 排除开发环境、生成物与敏感本地文件。它不能自动清理已经跟踪的文件。 |  |
| [`AGENTS.md`](../../AGENTS.md) | 先读产品权限、比赛范围、测试与提交约定。处理历史进度时只引用必要且已脱敏的事实。 |  |
| [`Install-Windows.cmd`](../../Install-Windows.cmd) | 切到根目录，选择 Windows Python 启动器运行 install_desktop.py，并转发安装参数。 |  |
| [`README.md`](../../README.md) | 项目首页和早期试用入口。平台状态随阶段变化，不能仅凭开头判断目前部署状态。 |  |
| [`requirements-agentarts.txt`](../../requirements-agentarts.txt) | 单独的云端运行时 SDK 依赖。镜像构建时改名为 requirements.txt。 |  |
| [`requirements-assistant.txt`](../../requirements-assistant.txt) | 完整桌面依赖，包含基础桌面清单及文档、媒体、Office 等可选功能所需组件。 |  |
| [`requirements-browser.txt`](../../requirements-browser.txt) | 独立网页任务的 Playwright 依赖，浏览器二进制另行准备。 |  |
| [`requirements-desktop.txt`](../../requirements-desktop.txt) | 截图、系统采样、PDF 文本层和 Windows UIA 等基础依赖。 |  |

## scripts

| 文件 | 职责与使用时机 | 建议入口 |
|---|---|---|
| [`scripts/build_agentarts_image.ps1`](../../scripts/build_agentarts_image.ps1) | PowerShell 打包和构建规划镜像，按选项推送 SWR。实际发布前核对架构与授权。 |  |
| [`scripts/build_agentarts_image.sh`](../../scripts/build_agentarts_image.sh) | Bash 版本的镜像构建脚本，按组织、标签和架构构建，带 --push 才推送。 |  |
| [`scripts/check-mod-downloads.py`](../../scripts/check-mod-downloads.py) | 显式选择的 CDN 联网冒烟检查，在临时目录处理测试文件。不要当成默认离线检查。 | [`check`](../../scripts/check-mod-downloads.py#L11) |
| [`scripts/check_delivery.py`](../../scripts/check_delivery.py) | 用合成变体检查交付路由与生成物，不应把同源样本包装为独立盲测。 | [`main`](../../scripts/check_delivery.py#L119) · [`routing`](../../scripts/check_delivery.py#L21) |
| [`scripts/check_handoff.py`](../../scripts/check_handoff.py) | 构造工具目录、协议样例并核对规划包。默认检查，--write 会重写两份生成文档。 | [`catalog_md`](../../scripts/check_handoff.py#L18) · [`examples`](../../scripts/check_handoff.py#L38) |
| [`scripts/check_holdout.py`](../../scripts/check_holdout.py) | 分开预测与标签评分，检查保留样本。先看参数模式，不要把示例回放误读为真实用户分布。 | [`fixture`](../../scripts/check_holdout.py#L29) · [`check_files`](../../scripts/check_holdout.py#L48) |
| [`scripts/check_inference.py`](../../scripts/check_inference.py) | 脚本化回放本地路由、说明预载和规划请求，衡量调用路径而非真实供应商延迟。 | [`replay`](../../scripts/check_inference.py#L26) · [`check`](../../scripts/check_inference.py#L78) |
| [`scripts/check_planner.py`](../../scripts/check_planner.py) | 在隔离规划镜像内用示例模型检查 SDK 入口与协议，需有运行时依赖。 | [`ExampleModel`](../../scripts/check_planner.py#L10) |
| [`scripts/check_prefix.py`](../../scripts/check_prefix.py) | 比较 UTF-8 序列化公共前缀，未计供应商实际 token 与缓存命中。 | [`compare`](../../scripts/check_prefix.py#L15) |
| [`scripts/check_recall.py`](../../scripts/check_recall.py) | 合成数据上的本地记忆检索检查，不需要真实用户数据库。 | [`benchmark`](../../scripts/check_recall.py#L10) · [`descriptive`](../../scripts/check_recall.py#L32) |
| [`scripts/check_workbench.py`](../../scripts/check_workbench.py) | 中文目标到工具建议的离线回归，区分计划命中和实际执行成功。 | [`main`](../../scripts/check_workbench.py#L127) · [`cases`](../../scripts/check_workbench.py#L98) |
| [`scripts/doctor.sh`](../../scripts/doctor.sh) | 检查开发工具与环境。只查本地时带 --offline。 |  |
| [`scripts/import-r2-rules.py`](../../scripts/import-r2-rules.py) | 从已审核的上游描述生成 r2rules.json，改规则时保留来源与许可说明。 | [`dump`](../../scripts/import-r2-rules.py#L27) |
| [`scripts/install_desktop.py`](../../scripts/install_desktop.py) | 安装源文件白名单、版本目录、依赖及自检，写入启动器。核对实际安装副本与源码是否一致。 | [`main`](../../scripts/install_desktop.py#L122) · [`sources`](../../scripts/install_desktop.py#L17) |
| [`scripts/memory-cleanup-button.pyw`](../../scripts/memory-cleanup-button.pyw) | Windows 上由用户单独启动的内存整理按钮入口。不要注册为模型回调。 | 看文件顶层定义 |
| [`scripts/package_planner.py`](../../scripts/package_planner.py) | 按固定白名单生成规划 ZIP、依赖清单和 Dockerfile。不会打包完整客户端。 | [`package`](../../scripts/package_planner.py#L12) |
| [`scripts/setup.sh`](../../scripts/setup.sh) | 检查 Bash、Git、curl 等基础工具；--install-missing 才尝试补装，不负责桌面完整依赖。 |  |

## experiments/memory-vector-retrieval

| 文件 | 职责与使用时机 | 建议入口 |
|---|---|---|
| [`experiments/memory-vector-retrieval/fixture.json`](../../experiments/memory-vector-retrieval/fixture.json) | 长期记忆实验的小型样本与查询输入，仅供实验复现。 |  |
| [`experiments/memory-vector-retrieval/related_bench.py`](../../experiments/memory-vector-retrieval/related_bench.py) | 用带标记的样本比较低比特模型下的关联记忆检索，区别于生产运行时。 | [`main`](../../experiments/memory-vector-retrieval/related_bench.py#L48) |
| [`experiments/memory-vector-retrieval/verify.py`](../../experiments/memory-vector-retrieval/verify.py) | 验证嵌入、持久化、召回和展开的实验入口。先看模型和数据路径参数。 | [`main`](../../experiments/memory-vector-retrieval/verify.py#L183) · [`Embedder`](../../experiments/memory-vector-retrieval/verify.py#L26) |

## integrations/chatgpt-sites

| 文件 | 职责与使用时机 | 建议入口 |
|---|---|---|
| [`integrations/chatgpt-sites/history-cache.patch`](../../integrations/chatgpt-sites/history-cache.patch) | 给另一套 Sites worker 的历史上下文缓存补丁。目标文件不在本项目的 Python 客户端中，不能直接当模块导入。 |  |
