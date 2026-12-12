# Windows 系统设置助手

在 [桌面助手](desktop-workflows.md) 的工具菜单选择「Windows 系统设置」，也可在对话中输入 `/settings` 加一句需求。打开面板只选择功能，不会立即修改系统。下拉菜单可纠正识别结果。未配置模型时仍可使用本机功能。

从「桌面协助」可把当前需求带到[桌面操作助手](desktop-operator.md)。先打开系统页，再绑定实际窗口。默认先找选项，保留原有的用户确认流程。

## 哪些可以直接做

| 需求 | 助手能做什么 | 需要用户决定什么 |
| --- | --- | --- |
| 合上笔记本盖子后继续下载 | 检查合盖开关和当前方案，预览接电时合盖不采取操作、空闲不睡眠两项值。确认后只写入需要改变的项。 | 核对散热和供电，完成后手动恢复。 |
| 用电池时 15 分钟后睡眠 | 读取和调整接电或电池模式的空闲睡眠计时。 | 确认供电方式和分钟数。 |
| 让屏幕先灭，电脑继续工作 | 独立调整屏幕空闲计时，同时列出睡眠时间。 | 关闭屏幕不会延长睡眠时间，需分别确认。 |
| 开机为什么有这么多软件 | 枚举常见 Run 登记名及个人、公共启动目录名称，可对选定名称做 AI 分析。 | 在系统启动页核对启用状态，在任务管理器看启动影响，自己决定开关。 |
| 改默认浏览器 | 读取 HTTP、HTTPS 的关联应用名称，打开默认应用页，支持改后对比。 | 在 Windows 中选择浏览器并确认。 |
| 打游戏时屏蔽通知 | 引导至通知设置，说明游戏、全屏规则和优先通知例外。 | 在 Windows 打开自动规则，并在游戏里复核。 |
| 两个屏幕显示不同内容 | 画出虚拟桌面的相对位置，标注坐标与区域大小，保留本次窗口的前后读数。 | 用 Win + P 选择扩展或复制，在显示设置中标识屏幕、排列和选择主屏。 |
| 声音或蓝牙 | 打开相应设置页并说明设备选择、音量和配对。 | 由用户选设备、核对配对码。 |

## 一次合盖下载的完整流程

1. 接上电源，输入「合上笔记本盖子后继续下载」。点「读取并对比」，核对电源方案、接电和电池值。
2. 点击「预览调整」。修改范围锁在接电，电池设置保留。即使开盖，接电时也会停止因空闲自动睡眠。拒绝或关闭预览不会写入。
3. 确认后程序核对方案、开关和旧值，先写本机记录，再逐项修改，重新激活同一方案并回读。回读只能确认方案数值。厂商电源管理、系统策略、休眠、断网或应用退出仍可能中断任务。
4. 保持进出风口畅通，不要把仍在运行的电脑放进背包。请先做短时间观察，确认该机型合盖后能正常散热和下载。
5. **方案修改会持续生效，关闭助手或完成下载都不会自动恢复。** 在「变更记录与恢复」选中原始修改，预览旧值并确认。恢复也要检查当前方案和数值，发现新的第三方修改会停止。

## 接口调查和实现取舍

### 电源方案

- [合盖动作](https://learn.microsoft.com/en-us/windows-hardware/customize/power-settings/power-button-and-lid-settings-lid-switch-close-action)、[空闲睡眠](https://learn.microsoft.com/en-us/windows-hardware/customize/power-settings/sleep-settings-sleep-idle-timeout)和[空闲熄屏](https://learn.microsoft.com/en-us/windows-hardware/customize/power-settings/display-settings-display-idle-timeout)是三个独立设置。合盖动作 0 表示不采取操作，两个时间设置按秒保存。助手允许 1 至 1440 分钟，仅接电允许把计时设为 0。这个范围是产品选择。
- 用 [GetPwrCapabilities](https://learn.microsoft.com/en-us/windows/win32/api/powerbase/nf-powerbase-getpwrcapabilities) 和 [LidPresent](https://learn.microsoft.com/en-us/windows/win32/api/winnt/ns-winnt-system_power_capabilities) 检查合盖开关。用 [PowerGetActiveScheme](https://learn.microsoft.com/en-us/windows/win32/api/powersetting/nf-powersetting-powergetactivescheme) 取得活动方案标识并释放系统分配的内存。通过 [PowrProf 接口](https://learn.microsoft.com/en-us/windows/win32/api/powersetting/) 读写 AC 或 DC 值，调用 PowerSetActiveScheme 应用更改。可对照 [powercfg 文档](https://learn.microsoft.com/en-us/windows-hardware/design/device-experiences/powercfg-command-line-options) 在测试机上复核。
- 系统多项写入没有统一事务。失败时只尝试恢复本次触碰且仍等于目标值的项。无法回读、没有权限或方案切换时，记录可能显示「需手动核对」。程序异常退出可能留下「待复核」，可重启后从原始记录预览恢复。恢复过程也可能被系统拒绝。不会主动请求管理员权限。历史保存在桌面数据目录的 settings.sqlite3，界面展示最近 100 条。
- 合盖操作默认只支持接电保持运行。若需改为合盖睡眠或关机，进入控制面板的电源选项，选择「选择关闭盖子的功能」。现代待机和企业策略可能限制具体行为。

### 启动项、应用关联和显示

- 读取 [Run 登记项](https://learn.microsoft.com/en-us/windows/win32/setupapi/run-and-runonce-registry-keys) 与[启动目录](https://support.microsoft.com/en-us/windows/experience/startup-boot/configure-startup-applications-in-windows)。不执行登记命令，不打开快捷方式。未覆盖全部打包应用启动任务、计划任务和服务。登记名可能与发布者不同，已禁用的应用仍可留在登记表中。
- 遵循 [Windows 默认应用平台](https://learn.microsoft.com/windows/apps/develop/windows-integration/default-apps-platform) 的用户选择流程。通过 [AssocQueryStringW](https://learn.microsoft.com/en-us/windows/win32/api/shlwapi/nf-shlwapi-assocquerystringw) 和[协议查询标志](https://learn.microsoft.com/en-us/windows/win32/shell/assocf_str) 读取当前应用友好名称，不写入 UserChoice。显示名称相同未必代表同一版本。
- [EnumDisplayMonitors](https://learn.microsoft.com/en-us/windows/win32/api/winuser/nf-winuser-enumdisplaymonitors) 返回桌面矩形，显示器缩放、镜像和虚拟驱动可能改变结果。助手字母只用于读图，物理编号以系统的标识按钮为准。为避免切断当前桌面，交给用户在 [Windows 显示设置](https://support.microsoft.com/en-us/windows/hardware/display-graphics/how-to-use-multiple-monitors-in-windows) 中确认。
- [游戏免打扰](https://support.microsoft.com/en-us/windows/experience/notifications-and-do-not-disturb-in-windows)和应用内提示分开管理。Windows 11 可用「自动开启请勿打扰 → 玩游戏时」，Windows 10 可查找「专注助手」。本版没有读写自动规则。所有系统入口使用[固定设置页](https://learn.microsoft.com/en-us/windows/apps/develop/launch/launch-settings)，具体选项受 Windows 版本和管理策略影响。

## AI 与隐私

本地规则只做页面选择和参数预填。点「请 AI 分析」并确认后，发送需求和固定目录。合盖保持运行或取消计时的 AI 建议会进入现有风险审查。拒绝可附加修改意见。即便同意建议，也需要再点击预览并确认具体数值。模型不能提供可执行路径、命令、设置 URI 或写入凭据。

「选启动项分析」由用户另行选取最多 10 个名称并确认发送。仅发送选中名称和序号。名称可能包含个人信息，请在发送前检查。用途仅是模型推测，不能据此判定软件可信或应该禁用。

## 验收范围

Linux 运行 `python -m unittest discover -s tests -p test_settings.py -v`。模拟后端覆盖需求选择、启动项分析、供电隔离、确认、重启后恢复、方案变化、外部修改、部分失败回退和拒绝反馈。

待 Windows 真机验证。先用相对低影响的熄屏时间测试预览、取消、应用和重开恢复，再在有合盖传感器且散热合适的测试机核对 AC、DC 行为。其余项目与 Windows 启动页、默认应用、通知和显示设置逐项比对。在线模型、不同系统版本和设备策略均待联调。
