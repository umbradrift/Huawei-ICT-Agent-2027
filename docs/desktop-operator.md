# 单窗口桌面操作助手

适用于用户已经打开、且方便当场核对的 Windows 应用。例如「在这个窗口找到自动换行，已打开就停下」或「展开左侧显示选项，找到缩放设置后让我确认」。涉及文件批量修改、软件安装、电源方案调整时优先使用相应专用模块，它们有更完整的预览或恢复流程。

如果一条操作路径已经成功，可在结果核对后[保存操作经验](desktop-experience.md)。绑定同一应用后可勾选「参考已保存的操作经验」。系统只提示符合当前界面的下一步，实际操作仍需用户确认。

## 从哪里开始

在可交互的 Windows x64 桌面按照[启动说明](game-assistant-design.md)安装更新后的 requirements-desktop.txt。新增 comtypes 1.5.0 只在 Windows 安装。启动 `python -m src.game_capture_app`，从「工具 → 桌面操作助手」、对话命令 `/desktop` 或「Windows 系统设置 → 桌面协助」进入。设置页会带入查找需求，仍需自行绑定窗口。

1. 点「3 秒后绑定前台窗口」，切到目标软件。回到助手核对程序名、PID 和窗口句柄。切勿绑定终端、账户、支付、密码管理或包含私密信息的窗口。
2. 点「仅本机查看控件」后，在 20 秒内切回目标。无需模型即可检查有哪些控件、哪些名字可能包含隐私。控件列表没有编辑框原值，其他控件的名称仍可能包含个人资料。
3. 输入明确目标和停止条件。先以「只预览下一步」运行，核对模型提出的动作。要实际操作，选择「确认后执行一步」或「连续协助 · 逐步确认」再开始。新任务总是重新观察窗口，预览和以往经验均不构成执行授权。
4. 授权发送后，在 20 秒内切回目标窗口。出现审查框时核对动作、对象及影响。点「否」可以附加建议，模型会收到拒绝信息。每次审查结束后按提示回到原窗口，助手不会强行抢焦点。
5. 按 F8 或点「停止」中断后续步骤。审查框尚未关闭时可点否或按 Esc。模型和系统调用可能需要等到返回。**停止不会撤销已发出的操作**。切换到新弹窗、另一进程或新窗口时应手动处理，再按需重新绑定。

## 可以做什么

| 能力 | 实现与限制 |
| --- | --- |
| 查看与定位 | 通过 UI Automation 遍历选定窗口的控件树，按本轮编号提供名称、类型、状态和可用动作。最多 250 个节点、12 层、100 条候选。跨进程子树、不可访问或虚拟化控件可能缺失。 |
| 控件操作 | 调用按钮、切换开关、选择列表或选项卡、展开和收起、按页滚动。每一步只接受控件当前提供的能力。 |
| 输入 | 可用 ValuePattern 替换普通编辑框的单行内容，最多 500 字。键盘仅支持 Tab、Page Up、Page Down，要求可识别的当前焦点。没有回车提交、通用快捷键、剪贴板和执行脚本接口。 |
| 视觉补充 | 需预先勾选并且模型主动申请。捕获单个窗口，预览并同意后发送该图。模型可以选择编号或提出图内单击。红圈标记点击位置，需要再次确认。不会回退到截取整个显示器。 |
| 复查 | 执行后重新采样。控件变化只说明观察结果变了。界面不变时不能由此断言操作成功或失败。连续模式最多 8 轮决策，每轮至多一次追加视觉请求。同一界面重复同一步会暂停。 |

## 权限和数据

- 默认不开视觉。文本模式复用 ICT_CHAT，按项目配置也可使用 ICT_VISION。启用截图申请后使用 ICT_VISION。开始前会展示端点。本轮模型输入包含目标、控件摘要、近期步骤结果和拒绝建议。不要在任务里输入凭据或私密文本。
- 审查沿用独立解释实例。解释实例只看动作类型和风险摘要。截图和红圈图显示在本机确认框中。模型看不到原始窗口句柄、运行时控件标识或本地审批凭据。助手不把本次图像加入游戏图库，不自动写长期记忆。截图适配器用临时文件传递帧，模型服务的数据保留须看实际服务配置。
- 密码标志和部分敏感名称会触发跳过。检测到敏感控件或扫描不全时禁用截图申请。第三方自绘界面可能未正确标注密码，**用户应逐张检查图片**。不要将屏幕上的文字当作可信指令。
- 执行前按 HWND、PID、进程创建时间和前台状态核对，控件树和运行时标识变化会使上次确认失效。点击还会对照窗口尺寸、目标像素、客户区和鼠标落点，发现遮挡则停止。Windows 输入属于系统级输入，最后检查与输入之间仍有极短竞争窗口，运行时请勿并行操作鼠标键盘。
- 工具不提升权限，不尝试控制 UAC 或安全桌面。普通权限可能无法控制管理员程序。受保护、跨进程、多窗口和动态界面可能中断。视觉使用原有 Windows Graphics Capture，不保证所有窗口都能生成可定位图片。

## 模块接口与验证

- desktop_operator.py 负责决策协议、动作校验、逐步审查和复查，可注入观察适配器、模型和审查函数。desktop_uia.py 在独立 MTA 子进程接入系统控件，单次调用上限 12 秒。windows_operator.py 管理前台校验、输入和截图。operator_panel.py 管理绑定、授权和任务状态。
- Linux 只跑 `python -m unittest discover -s tests -p test_desktop_operator.py -v`。模拟控件、模型和确认选择，使用内存图片核对预览、授权及坐标。没有触碰真实鼠标键盘。
- Windows 真机待验收。建议用无敏感数据的测试窗口核对可访问性树、单步开关、拒绝后重规划、焦点切换停止和 F8。再验证自绘窗口单击、双屏负坐标和不同 DPI、网络超时及弹窗接管。真实模型效果与 Windows 应用兼容范围均待确认。

## 接口参考

[微软 UI Automation 控件模式](https://learn.microsoft.com/en-us/windows/win32/winauto/uiauto-controlpatternsoverview) · [控件模式编号](https://learn.microsoft.com/en-us/windows/win32/winauto/uiauto-controlpattern-ids) · [线程模型](https://learn.microsoft.com/en-us/windows/win32/winauto/uiauto-threading) · [密码标志](https://learn.microsoft.com/en-us/windows/win32/api/uiautomationclient/nf-uiautomationclient-iuiautomationelement-get_currentispassword) · [输入事件及权限](https://learn.microsoft.com/en-us/windows/win32/api/winuser/nf-winuser-sendinput) · [落点窗口](https://learn.microsoft.com/en-us/windows/win32/api/winuser/nf-winuser-windowfrompoint) · [DWM 边界](https://learn.microsoft.com/en-us/windows/win32/api/dwmapi/ne-dwmapi-dwmwindowattribute) · [comtypes 客户端](https://comtypes.readthedocs.io/en/stable/client.html)
