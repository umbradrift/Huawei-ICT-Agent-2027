# 内存整理参数恢复

`%LOCALAPPDATA%\ICTAgent\memory-cleanup.json` 只接受下面的 JSON。

```json
{"mode":"default"}
```

`default` 是普通清理，`full` 是全量清理。文件缺失或无效时按钮按普通清理运行。恢复时调用设置工具把模式写成 `default`。仅在用户要求调整时调用设置工具。

宿主以只读资料提供本页，只绑定配置文件的设置工具。安装目录内的手册、按钮脚本及官方 Mem Reduct 3.5.2 x64 EXE 由宿主管理。将 EXE 放在按钮脚本同目录，用户通过 Windows 桌面快捷方式打开 `scripts/memory-cleanup-button.pyw`，由 Mem Reduct 处理提权与结果。助手工具表只注册绑定后返回的设置函数，工具参数只有 `mode`。

从「工具 → 内存清理参数」修改，也可在游戏对话输入「把内存清理改成普通清理」并确认。打开「内存参数恢复手册」只能读取内容。运行清理由用户点击「一键内存整理」。
