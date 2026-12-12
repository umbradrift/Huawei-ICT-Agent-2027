# 高风险操作的单步确认

文件整理、跨游戏 MOD、Minecraft 副本、独立网页任务和游戏对话内的网页操作共用同一套检查。普通查询和阅读资料不弹窗。只有模型准备调用工具时才检查，读取网页和检索资料仍沿用原来的内容审核。

## 用户看到什么

例如助手准备给游戏添加一个看起来只有贴图的包。程序解析后发现它还依赖一个 DLL，于是暂停展示方案。弹窗列出受影响的项目和文件，并说明启动游戏时第三方代码可能获得与玩家相同的权限。此时游戏目录没有改变。

- 选「是，仅这一次」后继续当前动作。文件移动进入整理草稿，MOD 进入部署预览，仍需用户单独确认应用。网页动作在原有网站与请求限制内继续。
- 选「否，换个方案」、按 Esc 或关闭审查框，当前动作作废。原模型收到「用户不同意这个操作，本步未执行」，保留已有步骤，在剩余轮数内改用其他方案或询问用户。同一轮工作流内相同的被拒请求不重复弹窗。已用完轮数时沿用原有停止规则。
- 解释服务故障时保留本机固定风险说明。审查界面不可用或没有明确同意就不能执行。退出应用不会保存可复用的同意记录。

## 具体检查

| 入口 | 检查对象 | 暂停条件 |
| --- | --- | --- |
| 文件助手 | 展开规则后的源路径和目标路径，含用户选定的根目录 | 涉及程序、脚本、快捷方式、启动目录、System32 等敏感位置，或一次至少移动或改名 50 个文件 |
| 跨游戏 MOD | 受管项目和实际文件差异，包含自动补齐的依赖 | 加入可执行代码、覆盖文件、更新中移除旧文件、卸载、批量停用或恢复原版 |
| Minecraft | 通过版本求解的副本变更 | 实际新增 JAR 或停用模组，拒绝后不记录为可应用的预览 |
| 网页 | 模型指定的网址、控件文字、链接或表单目标、填写内容与所选项 | 购买、支付、提交订单、删除账号或清空资料等中英文特征。交互前再次核对控件是否仍然一致 |

50 个是项目的初始阈值。用户主动选择的网页起始地址、手动部署按钮、内存清理仍走原有的用户操作流程。MOD 的下载、校验和缓存可以发生在审查之前，拒绝后不会把被拒方案写入游戏目录。

文件移动参数和网页动作另查危险命令特征，覆盖磁盘或分区操作、递归或通配符删除、降低防护、修改注册表或启动配置、动态执行脚本。匹配会归一化全半角、大小写、空白、部分不可见字符和网址转义。命中说明文本有风险，不能据此断定它会执行。命令行工具没有开放给模型，点「是」也不能开启。匹配会误报，也可能漏掉变体、隐藏行为或没有明确文字的按钮。它不能替代权限限制、文件校验、恶意代码检测或网页内容审核。

## 接入约定

- 每个任务新建一个 `Gate`。桌面工作线程用 `services.reviews.reviewer(endpoint)` 取得回调，只有命中风险才额外发起一次解释请求。使用当前任务已授权的模型端点，新建只含系统与用户消息的独立会话，不继承原对话、记忆和工具。
- 解释请求只附操作名、白名单关键词、影响数量和本机风险说明，不向解释模型发送原始路径、网址参数或网页正文。原始待审参数在本机只读区域显示。模型仅能写解释，无权作决定。只有桌面返回布尔值 `True` 生效。
- 同步暂停在工具步骤，拒绝写入 `user_denied`，缺少确认通道写入 `review_unavailable`。拒绝不回放此前的工具，不把解释文本拼回主模型。桌面弹窗由主线程处理。
- 运行 `python -m unittest discover -s tests`。已有 Playwright 和 Chromium 的环境设置 `ICT_TEST_PLAYWRIGHT=1` 可加跑本地合成网页测试。请勿用真实订单、真实账号删除或磁盘操作做验收。

## 规则依据

[Microsoft 磁盘清理](https://learn.microsoft.com/en-us/windows-server/administration/windows-commands/clean)和[文件删除](https://learn.microsoft.com/en-us/windows-server/administration/windows-commands/del)说明可能造成的数据损失。[Defender 设置](https://learn.microsoft.com/powershell/module/defender/set-mppreference)、[启动配置](https://learn.microsoft.com/en-us/windows-hardware/manufacture/desktop/bcdedit-command-line-options)和 [PowerShell 动态执行](https://learn.microsoft.com/en-us/powershell/scripting/learn/deep-dives/avoid-using-invoke-expression)用于确定系统风险类别。人工确认和权限隔离参考 [OWASP 提示注入防护建议](https://cheatsheetseries.owasp.org/cheatsheets/LLM_Prompt_Injection_Prevention_Cheat_Sheet.html)。具体匹配规则和阈值由项目选定。
