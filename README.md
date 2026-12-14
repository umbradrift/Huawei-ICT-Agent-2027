# Huawei-ICT-Agent-2027
华为 ICT 大赛创新赛智能体开发项目

## 项目目标
发现人类使用计算机设备时仍然存在的交互缺陷，并通过智能体解决实际问题。

开发方式：Vibe Coding。用户负责产品需求与验收，AI 负责工程实现。当前原型为 Python 编写的 Windows 桌面助手，云端 AgentArts 接入待验证。

## 通用 Agent 开发进度

[迈向通用 Agent 的三轮开发计划](docs/general-agent/README.md)包含运行逻辑、缓存实测设计、21 个工作包和验收条件。[本轮试用说明和测试结果](docs/general-agent/status.md)涵盖多源核对、按键对齐、断点恢复及用量预留。

## 在 Windows 上试用

准备带 Tk 的 64 位 Python 3.11+，解压项目后双击 `Install-Windows.cmd`。安装需要联网获取依赖。打开「智能工作台」，输入目标，点击「创建任务」和「本机拆解或重排」即可查看计划。可先用临时目录预览整理方案。

[通用桌面助手使用和验收](docs/desktop-general.md)包含 148 项工具的入口说明、离线网页转工作簿示例、安装版本检查、今日简报和流程回放。

## 离线演练

从「智能工作台 → 流程 → 离线演练」运行六个场景，或在仓库根目录执行 `python -m src.desk.rehearsal`。用临时样本验证备份恢复、任务中断、拒绝和规划协议。无需云端账号。

## 文档

- [离线演练与 AgentArts 联调交接](docs/agentarts-handoff.md)
- [第十六、十七批 · 复合目标和本机交付（151–170）](docs/desktop-151-170.md)
- [第十一至十五批与智能工作空间（101–150）](docs/desktop-101-150.md)
- [智能工作台与第六至第十批（51–100）](docs/workbench.md)
- [AI 开发规范](AGENTS.md)
- [赛事约束](docs/competition.md)
- [选题记录](docs/ideas.md)
- [需求记录](docs/requirements.md)
- [开发进度](docs/progress.md)
- [通用任务中心、长期记忆与十八类能力](docs/assistant.md)
- [常用工具第一批（01–10）与 Windows 验收步骤](docs/everyday.md)
- [办公与学习第二批（11–20）与 Windows 验收步骤](docs/study.md)
- [深度 Windows 系统能力第三批（21–30）与验收步骤](docs/system-tools.md)
- [游戏分析与档案第四批、智能体协作第五批（31–50）及验收步骤](docs/companion.md)
- [电脑助手与跨模块联合排查](docs/computer-agent.md)
- [桌面工具与启动方式](docs/desktop-workflows.md)
- [磁盘空间助手](docs/disk-space.md)
- [软件安装与管理](docs/software.md)
- [电脑故障诊断](docs/diagnostics.md)
- [Windows 系统设置助手](docs/windows-settings.md)
- [桌面操作助手](docs/desktop-operator.md)
- [桌面操作经验与长期记忆](docs/desktop-experience.md)
- [云端环境、Windows 协作与密钥配置](docs/environment.md)
- [AgentArts SDK、API 与部署](docs/agentarts.md)

## 云端开发

在已检出仓库的 Linux 任务中执行：

```bash
bash scripts/setup.sh
bash scripts/doctor.sh
```

手机可使用已发布的 Codex Cloud 环境。控制台关联和发布步骤见[环境文档](docs/environment.md#创建可重复使用的-codex-cloud-环境)。桌面运行依赖见[启动说明](docs/desktop-workflows.md)。Windows 专属行为以原生 Windows 验证结果为准。
