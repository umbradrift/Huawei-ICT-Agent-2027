# 一键排查游戏性能问题

桌面宿主从用户选中的游戏窗口取得 PID，询问重现卡顿的游戏路线和目标 FPS，再调用 `src.game_performance.diagnose(pid, fps, scene, executable, seconds=30)`。允许用户在游戏过程中继续操作。采集期间留在同一场景。默认抓取 30 秒，可选 10–180 秒。

Windows 依赖见 requirements-desktop.txt。下载 [PresentMon 2.6.1 x64 控制台程序](https://github.com/GameTechDev/PresentMon/releases/tag/v2.6.1)，宿主传入其路径。入口会校验官方发布文件的 SHA-256。独立运行示例：

```powershell
python -m src.game_performance --pid 1234 --fps 120 --scene "同一路线跑图" --presentmon C:\Tools\PresentMon-2.6.1-x64.exe
```

## 模型如何处理结果

- insufficient 时说明原因，重新选择游戏或采一段实际游玩画面。采集异常时展示错误，检查进程、工具及 ETW 权限。
- within_target 表示此次样本的应用呈现间隔符合初筛条件。帧生成、显示输出节奏、网络和输入延迟需要各自采样。用户仍感到卡顿时先核对重现条件。
- investigate 时报告 P99、长帧次数、最慢几帧的相对时间和观察到的负载。报告每个采样周期内整机 CPU 和内存概况的汇总。GPU 数据不足时保留未知。向玩家建议一项对照实验，必要时补采 WPR 轨迹以核对 CPU、磁盘、调度与缺页；本版 WPR 由外部工具采集。RAMMap 可供人工深入查看内存组成。
- 保存基线报告。确认用户只改变一项设置，并在相同路线、相同供电和插帧状态下重新调用 diagnose。用 compare(before, after) 比较 P99 与每分钟长帧数。observed_improvement / observed_regression 只描述本轮观察，结论不稳时重复对照。模型可在用户认可后把经复测的设置及设备条件写入统一记忆。
- 分析采用应用提交帧间隔、主交换链和最近秩百分位。长帧阈值为目标帧预算两倍与 33.3 ms 中较高者。P99 变化 10% 且长帧频率同向或持平才报告可见变化。所有阈值均为首版启发式，需用真机样本校准。
