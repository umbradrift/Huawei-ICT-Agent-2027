# 电脑故障诊断

在 Windows [桌面工具](desktop-workflows.md)选择「工具 → 电脑故障诊断」，也可以输入 `/diag`、`/diag 软件闪退` 或「我的耳机没声音」。只打开面板不会启动检查。适合先定位原因范围，再一次尝试一个改动。

## 复现与复查

1. 写清症状和出现时间，按描述选范围或手动切换。若知道程序名，例如 `sample.exe`，可以填写文件名。留空会显示本机其他应用的崩溃线索。
2. 点击「开始只读排查」，先核对报告中的时间、程序名或设备。没有记录、缺少可选传感器和检查失败会分别标注。应用和综合排查可关联[软件助手](software.md)已保存的扫描变化。
3. 如需 AI 帮助，点击「请 AI 分析」，逐项查看待发送内容和接收端，再决定是否发送。AI 从当前报告选择一个优先核对的编号，给出解释和追问。下一步取自本机建议，回复没有命令执行权限。
4. 用户自行核实和操作。面板可打开软件管理、磁盘空间、网络设置和设备管理器。软件安装和文件处理仍沿用对应模块的确认流程。
5. 保持症状、程序、范围和联网选项不变，点击「原范围复查」。复查只与当前窗口上一次报告比较。若改了排查对象，重新开始。最后写下实际尝试和问题是否仍然出现。
6. 可选「预览并保存记忆」。确认后用现有向量端点写入统一记忆库。以后「查看以往诊断」只在本机按范围和程序名读取最近 5 条本模块记忆。关闭窗口不自动保存报告。

## 每项检查能说明什么

| 范围 | 所看证据 | 解释边界 |
| --- | --- | --- |
| 软件打不开或闪退 | 近 24 小时最近 100 条 Application Error 1000 事件，程序名精确过滤，最多显示 6 条。另查系统卷、CPU 和内存。 | 模块名不等于出错根因。首次启动被阻止、未响应等情形可能没有事件。复查对比匹配到的事件记录号，滚动窗口和日志重置可能影响计数。 |
| 软件变化 | 软件助手最近 200 条记录中，7 天以内的新增、消失和版本变化。填写了程序名时，以不带扩展名的名称在产品名中匹配。 | 登记项名称和程序名可能不同。扫描时间只能提供先后线索。 |
| 网络 | 默认只看 Windows 连接配置和联网状态。勾选后尝试解析 www.microsoft.com，并向该站点发一次 HTTPS HEAD 请求，不跟随跳转。 | 测试请求会使用当前网络环境。站点拒绝、代理、DNS 缓存或超时都可能影响结果。单一站点无法代表游戏、其他网站或整个网络。 |
| 设备 | 查看未明确标记为离线、状态码非零的设备，最多采集 50 项，展示前 12 项。 | 已禁用可能是用户主动设置。没有错误码也不能排除线缆、供电或应用配置问题。 |
| 综合 | 以上范围，加上可选的 LibreHardwareMonitor 温度样本。CPU 取 3 次半秒采样平均值，内存和空间取单次值。 | 90% 占用或系统卷不足 5 GiB 仅用于提示核对。温度取可用样本最高值，不能直接判断降频。持续性能问题可进入游戏性能调优。 |

## 权限与验证

- Windows 适配器只运行预定义只读查询，用户文字、文件名和模型回复不拼入 PowerShell。没有自动重置网络、修改驱动、结束进程或卸载软件的动作。
- AI 接收预览中的症状文字、范围、检查摘要、建议和变化数值。不会额外附上原始日志、模块名、软件清单、设备名称或历史记忆。用户自行输入的名称、路径等会随问题发送。记忆草稿另含程序名和用户填写的尝试结果，保存前请再次核对。
- 使用现有桌面依赖和 Windows PowerShell。未配置模型也可以只做本机排查。AI 分析使用聊天端点，保存记忆使用向量端点。
- Linux 模拟入口为 `python -m unittest discover -s tests -p test_diagnostics.py -v`。待 Windows 实机核对事件查看器、设备管理器与报告的一致性，检查默认离线与勾选联网两种状态，再验证复查及模型交互。

## 微软接口参考

[应用崩溃事件](https://learn.microsoft.com/en-us/troubleshoot/windows-server/performance/troubleshoot-application-service-crashing-behavior) · [Get-WinEvent](https://learn.microsoft.com/en-us/powershell/module/microsoft.powershell.diagnostics/get-winevent?view=powershell-5.1) · [网络配置](https://learn.microsoft.com/en-us/powershell/module/netconnection/get-netconnectionprofile) · [域名解析](https://learn.microsoft.com/en-us/powershell/module/dnsclient/resolve-dnsname) · [设备状态码](https://learn.microsoft.com/en-us/windows/win32/cimwin32prov/win32-pnpentity) · [打开 Windows 设置](https://learn.microsoft.com/en-us/windows/apps/develop/launch/launch-settings)
