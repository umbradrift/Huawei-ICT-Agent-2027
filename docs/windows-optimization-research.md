# Windows 一键优化组件调研

面向用户提供「释放 C 盘空间」「游戏掉帧排查」「开机变快」等入口。模型负责解释现象、选择工具及判断复测结果。Windows 程序负责采样、校验参数、预览变更、执行固定动作和记录结果。本轮核查公开源码及文档，Windows 实机效果待测。

## PCL2 百宝箱内存优化

| 对象 | 核查到的实现 | 对接方式 |
| --- | --- | --- |
| PCL2 原版 | 原版公开的 `Application.xaml.vb` 有 `--memory` 参数，调用 `MemoryOptimizeInternal(False)`。源码以可用物理内存差值的 KiB 数作为退出码，异常返回 -1，且可能弹窗。百宝箱对应实现是占位。作者曾在讨论中给出 `ntdll.dll` 的 `NtSetSystemInformation` 声明。原版发行版的具体清理范围及调用顺序仍未公开证实，也未发现它调用 Mem Reduct 的公开证据。 | 若用户已安装原版，可将已验证版本的 `--memory` 作为显式调用的对照后端。独立测量结果，按该版本的约定解读退出码。 |
| PCL 社区版 | v2.14.6 的 `MemSwapService` 通过独立提权进程调度 `MemSwapWorks`，底层覆盖工作集、文件缓存、修改页列表、Standby 列表、注册表缓存和物理页合并。v2.15.1 已移除此功能。 | 可另做小型 Windows 工具，保留旧版底层调用与权限逻辑，换掉启动器 UI、服务容器和 IPC。它是社区版独立实现，释放量与原版的差异待实测。 |
| Mem Reduct（Henry++） | GPL-3.0，支持便携版和命令行，清理依赖 Windows Native API。v3.5.2 默认清理和全量清理各有固定范围。 | 作为独立的手动内存整理工具；Agent 记录前后采样，后续在 Windows 核对结果与分发方式。 |
| RAMMap / ISLC | Sysinternals RAMMap 适合观察内存类型和进程工作集。Wagnardsoft ISLC 主要清理 Standby 列表。 | RAMMap 用于人工诊断和验证。ISLC 只作为待验证的专项对照。Sysinternals 工具应来自微软官方分发渠道。 |

来源：[PCL 原版参数](https://github.com/Meloong-Git/PCL/blob/827f9a387edb6b54df53ed1edc0c1e07504c7b93/Plain%20Craft%20Launcher%202/Application.xaml.vb#L53)、[PCL 原版占位](https://github.com/Meloong-Git/PCL/blob/827f9a387edb6b54df53ed1edc0c1e07504c7b93/Plain%20Craft%20Launcher%202/Pages/PageOther/PageOtherTest.xaml.vb)、[作者回复](https://github.com/Meloong-Git/PCL/discussions/2500)、[社区版独立实现说明](https://github.com/Meloong-Git/PCL/discussions/6357)、[社区版服务](https://github.com/PCL-Community/PCL-CE/blob/v2.14.6/PCL.Core/App/Tools/MemSwapService.cs)、[社区版底层调用](https://github.com/PCL-Community/PCL-CE/blob/v2.14.6/PCL.Core/App/Tools/MemSwapWorks.cs)、[社区版互操作层](https://github.com/PCL-Community/PCL-CE/blob/v2.14.6/PCL.Core/Utils/OS/NtInterop.cs)、[社区版移除记录](https://github.com/PCL-Community/PCL-CE/pull/3067)、[Mem Reduct](https://github.com/henrypp/memreduct)、[RAMMap](https://learn.microsoft.com/sysinternals/downloads/rammap)、[ISLC](https://www.wagnardsoft.com/intelligent-standby-list-cleaner-islc)、[Sysinternals 分发 FAQ](https://learn.microsoft.com/sysinternals/license-faq)。

### 原版调用与独立提取

- **调用原版按钮对应的入口。** 助手可以从本机启动用户已有的官方发行版 EXE，传入 `--memory`。公开启动代码会直接进入内存优化分支并在处理后退出。需在实际发行版上核对与按钮的效果、提权交互和退出行为。
- **做成可独立运行的工具。** 社区版 v2.14.6 的底层操作集中在 `MemSwapWorks` 和 `NtInterop`。独立实现可用单次本机提权入口替换原启动器的 IPC 和 UI，把操作完成状态、权限错误和前后内存读数分别记录。提取前核对源码许可证及署名要求。该标签源码的 `All` 包含七项操作，移植时宜明确列出每项。
- **对照方式。** 在相同后台负载下交替测量原版按钮、原版命令行、独立组件和无操作基线。记录可用内存即时和短时变化。用于游戏场景时，追加硬缺页和 P99 帧时间，判断释放内存后有无长帧增加。

工作集统计的是驻留物理内存的页面。缩减工作集可能降低即时占用，但页面再次被访问时需要处理缺页，其中硬缺页会涉及文件或页面文件读取。若系统提交量已经贴近上限，清工作集也不能解决程序持续分配内存的问题。优先采集可用物理内存、提交量与上限、分进程工作集与私有内存，以及硬缺页和磁盘读活动。首版优先让用户选中占用明确的应用并正常退出。针对明确选中的闲置应用，可实验使用微软公开的 `EmptyWorkingSet`。全局清缓存仅用于有证据支持的问题诊断，不在游戏中周期运行。PCL 社区存在清理后变卡的个案反馈，不能据此判定普遍效果。来源：[Windows 工作集](https://learn.microsoft.com/windows/win32/memory/working-set)、[工作集信息](https://learn.microsoft.com/windows/win32/psapi/working-set-information)、[页面文件与提交量](https://learn.microsoft.com/troubleshoot/windows-client/performance/introduction-to-the-page-file)、[PCL 用户反馈](https://github.com/Meloong-Git/PCL/issues/7903)。

### Mem Reduct 与原版 PCL2 的性能比较

公开资料未找到采用相同 Windows 版本、机器、后台负载和采样口径的 PCL2 原版与 Mem Reduct 对照。原版社区讨论有 79% 降到 49% 的用户个案。Mem Reduct README 给出的 10%–50% 是项目自述的变化范围，未给出可与该个案直接换算的测试口径。两者都不能用来给即时释放量或游戏表现排名。 [PCL 用户报告](https://github.com/Meloong-Git/PCL/discussions/6357) · [Mem Reduct README](https://github.com/henrypp/memreduct/blob/v.3.5.2/README.md)

| 比较项 | PCL2 原版 | Mem Reduct v3.5.2 |
| --- | --- | --- |
| 独立可用 | 可单独触发 `--memory`，仍依赖原版 EXE。公开源码缺少功能本体。 | 官方便携版可独立使用。 |
| 清理范围 | 原版公开代码缺少具体操作，无法从源码对齐。 | 默认包含工作集、系统文件缓存、最低优先级 Standby 页、修改过的文件缓存、注册表缓存及内存页合并。全量模式另含整个 Standby 列表和修改页列表。 |
| 游戏表现 | 未找到同条件对照。有用户报告清理后卡顿。 | 清理减少的工作集如果很快再次访问，仍会缺页；可能需要重新读盘。同条件下应比较 P99 帧时间、长帧和硬缺页。 |

来源：[Mem Reduct 默认与全量范围](https://github.com/henrypp/memreduct/blob/v.3.5.2/src/main.h#L47-L67) · [PCL2 用户反馈](https://github.com/Meloong-Git/PCL/issues/7903) · [Windows 工作集](https://learn.microsoft.com/windows/win32/memory/working-set)。

项目将已下载的 Mem Reduct v3.5.2 便携版作为无需启动器的手动内存整理工具，原版 PCL2 保留用于 Windows 真机对照。用户在游戏外手动触发，Agent 读取独立采样并记录结果。其 `-clean` 使用内置默认掩码，`-clean:full` 选择全量；调用需要提权，正常清理后显示结果对话框。接入前需实测 UAC 和退出行为。游戏性能循环按现有设计保持只读采样和建议。 [命令行参数](https://github.com/henrypp/memreduct/blob/v.3.5.2/src/main.c#L2712-L2755) · [运行结果对话框](https://github.com/henrypp/memreduct/blob/v.3.5.2/src/main.c#L466-L494) · [调试设计](game-performance-tuning-loop.md)

## 可封装的 Windows 组件

| 优先级 | 用户入口 | 成熟工具或接口 | 执行条件与复测 |
| --- | --- | --- | --- |
| 首版 | C 盘快满了 | Windows 清理建议、Storage Sense、Disk Cleanup。可调用本机 Sysinternals DU 辅助统计。 | 按分类预览实际空间。回收站、下载目录和 Windows 回退文件单独确认。执行后读卷可用字节。[微软清理建议](https://support.microsoft.com/en-us/windows/experience/storage-filemanagement/free-up-drive-space-in-windows)、[cleanmgr](https://learn.microsoft.com/windows-server/administration/windows-commands/cleanmgr)、[DU](https://learn.microsoft.com/sysinternals/downloads/du) |
| 首版 | 游戏一卡一卡 | Intel PresentMon 捕获帧时间。WPR 采集 CPU、磁盘等诊断轨迹。 | 优先比较同场景的帧时间 P95/P99 和长帧次数。结合后台进程 Disk I/O、CPU 和缺页线索选择单项设置进行对照。[PresentMon CLI](https://github.com/GameTechDev/PresentMon/blob/main/README-ConsoleApplication.md)、[WPR](https://learn.microsoft.com/windows-hardware/test/wpt/wpr-command-line-options) |
| 首版 | 游戏开始前少点后台干扰 | Windows 进程采样与正常退出。Process Lasso ProBalance 作为已安装的外部方案，EcoQoS 作为原生按进程候选。 | 经用户选定，仅对明确的后台应用操作。压缩、下载、同步可优先使用应用自身暂停能力。复测游戏帧时间与后台资源占用。[Windows 正常退出](https://learn.microsoft.com/windows/win32/winmsg/wm-close)、[ProBalance](https://bitsum.com/apps/process-lasso/docs/algorithms/probalance/)、[EcoQoS](https://learn.microsoft.com/windows/win32/procthread/quality-of-service) |
| 首版 | 开机后半天不能用 | Windows 启动应用管理，Autorunsc CSV 辅助只读盘点。 | 展示软件名称、用途、启动影响与可恢复的禁用项。下一次启动后复查。Autorunsc 的扫描范围更广，扫描结果需区分普通应用与系统项。[启动应用](https://support.microsoft.com/en-us/windows/experience/startup-boot/configure-startup-applications-in-windows)、[Autoruns](https://learn.microsoft.com/sysinternals/downloads/autoruns) |
| 条件触发 | 插电打游戏，拔电要续航 | `GetSystemPowerStatus` 和 `powercfg`，以及 Windows 电源模式设置。 | 根据 AC/电池状态和当前计划决定是否调整。支持切换时保存原计划，游戏退出后恢复。复测温度、帧时间或续航相关指标。[电源状态](https://learn.microsoft.com/windows/win32/api/winbase/nf-winbase-getsystempowerstatus)、[powercfg](https://learn.microsoft.com/windows-hardware/design/device-experiences/powercfg-command-line-options) |
| 条件触发 | 游戏疑似跑在核显 | Windows 每应用图形首选项和受支持的设置页入口。 | 核对目标 EXE、机器是否有双 GPU、游戏实际使用的 GPU。通过设置页改动后重启游戏验证。[图形首选项](https://support.microsoft.com/en-au/windows/hardware/display-graphics/optimizations-for-windowed-games-in-windows-11)、[设置 URI](https://learn.microsoft.com/windows/apps/develop/launch/launch-settings-app) |
| 条件触发 | 盘慢或有异常 | `Get-StorageReliabilityCounter`、`Optimize-Volume -Analyze`、`defrag /O`。 | 优先排查硬件错误及剩余空间。有维护需求时按介质走 Windows 自己的方式，避免游戏期间启动重 I/O 任务。[可靠性计数器](https://learn.microsoft.com/powershell/module/storage/get-storagereliabilitycounter)、[卷优化](https://learn.microsoft.com/powershell/module/storage/optimize-volume)、[defrag](https://learn.microsoft.com/windows-server/administration/windows-commands/defrag) |
| 条件触发 | 游戏崩溃或缺文件 | Steam 客户端验证完整性。 | 明确目标游戏和受影响的本地修改。保留 MOD 和自定义文件的备份，再调用平台支持的工作流。用同场景重启复测。[Steam 官方指引](https://help.steampowered.com/en/faqs/view/0C48-FCBD-DA71-93EB) |
| 条件触发 | 软件打不开或系统组件报错 | Windows DISM 健康检查、SFC；有证据再修复。 | 解释耗时和提升权限的原因，记录退出状态和复测结果。[DISM](https://learn.microsoft.com/windows-hardware/manufacture/desktop/repair-a-windows-image)、[SFC](https://support.microsoft.com/en-us/windows/experience/backup-recovery/using-system-file-checker-in-windows) |
| 条件触发 | 网卡、丢包或域名打不开 | Windows 网卡计数、DNS 排查；明确是缓存问题时调用 `ipconfig /flushdns`。 | 分开测试本地网关、DNS 和目标地址。保护正在使用的代理、VPN 与远程会话。[网卡统计](https://learn.microsoft.com/powershell/module/netadapter/get-netadapterstatistics)、[DNS 排查](https://learn.microsoft.com/troubleshoot/windows-client/networking/troubleshoot-dns-client-resolution-issues)、[ipconfig](https://learn.microsoft.com/windows-server/administration/windows-commands/ipconfig) |
| 条件触发 | 游戏太大占满硬盘 | CompactGUI 或 Windows 文件压缩能力。 | 预计节省空间，验证启动与读取性能，并提供解压路径。CompactGUI 项目提示跳过使用 DirectStorage 的游戏。[CompactGUI](https://github.com/IridiumIO/CompactGUI) |
| 次要 | 检查已知出问题的软件版本 | WinGet 查询可更新的软件，按软件 ID 明确更新。 | 仅在存在版本相关故障或明确维护请求时给出项目清单。记录原版本及更新结果。[WinGet upgrade](https://learn.microsoft.com/windows/package-manager/winget/upgrade) |

微软 PC Manager 的 Boost、存储管理和体检适合参考交互。集成优先匹配有文档支持的原生入口与可复测的结果。[Microsoft PC Manager](https://pcmanager.microsoft.com/en-US)。

## Agent 工具与验收

- 单次执行顺序为采样、生成可读计划、按动作确认、执行固定入口、复采样。前端可以对多项兼容操作提供同一个确认按钮，并展示可撤回状态。模型传递动作 ID 和限定参数，由本机执行器校验。
- 测试 PCL2 原版、Mem Reduct、定向应用正常退出和无操作基线。可补充 PCL CE 全项、定向工作集收缩及低优先级 Standby 清理对照。相同硬件、后台负载及游戏路线下交替重复测量，分别采集即时、30 秒、2 分钟数据。
- 内存结果记录可用内存、提交量及硬缺页；游戏结果记录 P95/P99 帧时间与长帧次数；磁盘清理以实际可用字节为准。比较平均值以外的极端卡顿。若占用下降而长帧上升，结果标为未改善。
- 首版展示推荐使用「游戏掉帧排查」串起游戏识别、局部采样、单项变更及复测。统一记忆可保留用户偏好、实测有效的游戏设置与设备条件，后续遇到同样问题仍重新核对当前状态。
