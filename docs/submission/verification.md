# 桌面原型离线验收记录

2026-12-14 · Linux · Python 3.12.16 · [被测代码 d0b1e35](https://github.com/umbradrift/Huawei-ICT-Agent-2027/commit/d0b1e35bead71d698345bdee3a0c4081e89762f0)

在仓库根目录、依赖就绪的 Python 环境下运行。基础工具检查不会安装桌面依赖。Windows 依赖见 [requirements-assistant.txt](../../requirements-assistant.txt) 和 [安装器](../../scripts/install_desktop.py)。可选 Chromium 和云端 SDK 各有独立的依赖文件。

## 可复现命令与实测

| 命令 | 本次结果 |
| --- | --- |
| `bash scripts/setup.sh`、`bash scripts/doctor.sh --offline` | 基础检查通过 |
| `python -m compileall -q src scripts tests` | 通过 |
| `python -m unittest discover -s tests -v` | 510 项，507 通过，3 跳过，无失败或错误 |
| `python -m src.desk.selfcheck` | 148 个入口可注册。网页表格提取、清洗、汇总及工作簿内容核对通过。没有启用 UI 检查 |
| `python -m src.desk.rehearsal` | 7/7，覆盖重开、空结果、变更、拒绝、中断、模拟协议与多路重建 |
| `python -m scripts.check_workbench --scenarios` | 125 条已知中文请求和 25 项场景通过 |
| `python -m scripts.check_delivery` | 375 条措辞变体、5 类各 15 次文件交付、20 轮记忆失效检查通过 |
| `python -m scripts.check_holdout` | 6/6 公开练习题完成规划和交付。无独立封存题包结果 |
| `python -m scripts.check_inference` | 三项脚本任务，常规 9 次请求、首轮预带说明 6 次、本机 0 次，均核验内容与清单 |
| `python -m scripts.check_prefix` | 序列化字段等价。433 帧检索轨迹 A/G 公共前缀 70.17% / 77.13%，13 帧追加轨迹为 95.44% / 95.59% |
| `python -m scripts.check_recall` | 360 条合成记忆。编号查询前三命中 40/40，描述查询首位 38/60、前三 46/60、前十 58/60 |
| `python -m scripts.check_handoff` | 工具目录和示例匹配源码。两次生成源包摘要一致。隔离解压后通过 v1、v2 脚本决策对照 |

本机生成的规划源包 SHA-256 为 `c4dbcd9d1bec4444ca10b1f85603a06d8e0ba6c4010e43493a3bbc81f6cb2f3c`。摘要针对本次源码和压缩环境。换行转换、压缩库或代码改变后应重新记录。生成指令见[适配说明](gemini.md)。目录和协议样例仅在代码变化后运行 `python -m scripts.check_handoff --write` 更新，日常验证无需写文件。

从 Git 暂存内容导出到新的临时目录后，复跑全量测试、七个演练及交接契约检查，结果和源包摘要一致。

## 覆盖边界

1. 跳过项为 AgentArts SDK 进程内测试一项、原生 Chromium 交互测试两项。当前环境缺少对应可选依赖。其余离线协议测试使用脚本模型或模拟传输。
2. 未运行真实模型及华为云 API 验收，未构建或推送镜像，未开通或发布服务。未提供真实平台账单、实际缓存命中或云端可用性结论。
3. 本次没有原生 Windows 桌面验收。系统设置、采集、快捷键、交互式授权和外部应用兼容性仍需在目标设备核对。
4. 各组检查存在样本重叠。已知措辞和公开练习题参与过开发。预设交付任务直接指定计划。不得把这些数字相加作为独立任务总数，或据此声明任意任务的自主成功率。

[项目说明](README.md) · [完整工具目录](catalog.md) · [后续适配](gemini.md)
