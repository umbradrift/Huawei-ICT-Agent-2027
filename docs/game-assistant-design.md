# Windows 游戏助手：截图、悬浮控件和游戏记忆

调研日期 2026-12-10（北京时间）。本文包含首版原型与后续接口设计。Windows 游戏截图、独占全屏和各游戏兼容性还需真机验证。

## 当前原型与启动

首版目标是 Windows x64 交互式桌面。进入仓库，使用 x64 Python 3.10–3.14（Windows 安装器保留 Tcl/Tk）。

```powershell
py -m pip install --only-binary=windows-capture,dxcam -r requirements-desktop.txt
py -m src.game_capture_app
```

切到目标游戏，按 `Ctrl+Alt+F11` 绑定当前窗口。按 `Ctrl+Alt+F9` 或用小窗按钮截图。可用 `--capture-fkey 8` 改用 `Ctrl+Alt+F8`。小窗在绑定游戏处于前台时显示，独占全屏时仍优先使用快捷键。首版小窗提供聊天、截图与图库入口。

窗口无新帧、超时或返回全黑帧时，只在绑定游戏仍处于前台且能确认输出的情况下询问整屏截图。用户确认后须在 30 秒内回到原窗口再按截图键。第二次按下会隐藏助手浮窗并最小化图库，按原显示器句柄与设备名找 DXGI 输出。切走游戏、换屏、授权过期或设备匹配不唯一时取消。整屏输出可能包含其他通知或覆盖层。

原图与来源存入 `%LOCALAPPDATA%\ICTAgent\game-captures.sqlite3`。图库优先按识别出的游戏分组；未识别时按绑定进程名分组，支持预览、导入 PNG/JPEG/WebP、导出原图及复制截图 ID。导入时使用当前图库分组。相同可执行文件名的不同发行渠道目前会落在同一分组。首版使用 SDR PNG，原生 HDR 和按游戏身份别名归并仍需后续接入。图库支持单图提问与关联长期记忆，图片默认留在本机。

Windows 后端使用 PyPI 发布的 [windows-capture 2.0.1](https://pypi.org/project/windows-capture/2.0.1/) 和 [DXcam 0.3.0](https://pypi.org/project/dxcam/0.3.0/)。DXcam 该版本的公开 API 以适配器和输出编号选屏，原型使用固定版本的输出描述符按 HMONITOR 和设备名匹配，升级依赖后需重验双屏与混合显卡。现有测试使用模拟帧，下面的 Windows 真机用例仍待执行。

### 截图提问、记忆与回看

图库选中图片后，可以使用「问这张图」发送一次视觉问题，或用「记住截图」生成记忆草稿。每次发送都提示所选游戏和模型地址。超出 6 MiB 的图片发送缩小的 JPEG 附件，原始文件仍保留。整屏截图的弹窗会提示可能含通知或覆盖层。仅提问不会写记忆。

「记住截图」先展示标题和详述供审阅。确认后，向量接口只接收标题与详述，程序把记忆和 `game_id`、`capture_id` 证据指针存入统一记忆库。用「回看记忆证据」输入记忆 ID，可以离线查看对应截图并导出原图。截图 BLOB 仍留在图库。

| 配置项 | 用途 |
|---|---|
| `ICT_VISION_BASE_URL`、`ICT_VISION_MODEL`、`ICT_VISION_API_KEY` | 指向支持 Chat Completions 图像输入的服务，地址需包含服务所需的 API 前缀，如 `/v1`。 |
| `ICT_EMBEDDING_BASE_URL`、`ICT_EMBEDDING_MODEL`、`ICT_EMBEDDING_API_KEY` | 指向提供 `/embeddings` 的服务。只提问时可省略这一组。 |
| `ICT_MEMORY_DB`、`ICT_EMBEDDING_ID` | 可指定现有记忆库文件和其嵌入模型标识。缺省为图库旁的 `memory.sqlite3`，标识为端点地址与模型名的组合。复用现有库时也要确保嵌入版本和维数一致。 |

在启动桌面程序的终端设置以上环境变量。远程端点用 HTTPS 和自己的凭据，认证信息只从环境读取。支持无密钥的本机回环端点。图片和文本的发送确认各自绑定对应端点，接口重定向不会转发请求。

### 游戏助手主对话

在浮窗点「聊天」，或在图库点「游戏对话」。绑定游戏后尝试用进程名和已知别名选择手册。对于可能重名的通用进程，会在本机读取已绑定进程的路径以核对安装目录。未知进程不自动判定。对话顶部可手动选择，其选择不会重标已识别的捕获窗口。通过快捷键重新绑定可以切换窗口；也可明确确认将未知窗口归入某款游戏。

从图库点「问这张图」会把选中的行作为本轮附件，新一轮默认不带图。助手先根据问题选至多三个游戏手册章节和两个图形设置主题，再用这些内容与截图回答。聊天记录在当次运行期间按游戏分开，模型只接收当前游戏最近六轮的文字，截图仅随本轮正式答复发送。确认切换游戏时，上一款游戏的附件不会转入新对话。旧截图分组保留；已知进程别名的旧图可以在对应游戏的对话中使用。

勾选「本轮使用长期记忆」可让助手按需查找、展开并核验先前记录。有长期价值的新事实可以生成草稿，经用户审阅后才写入，如果附有截图，保存记忆时也保存截图证据指针。普通文字对话可设 `ICT_CHAT_BASE_URL`、`ICT_CHAT_MODEL`、`ICT_CHAT_API_KEY`；未指定时沿用视觉端点。有附图的对话直接使用视觉端点。聊天、截图和记忆文本的发送范围在确认时展示。冷门游戏可从工具菜单登记，也可在对话确认模型识别出的公开游戏名。联网建册使用独立研究与审核模型。[配置及验收](desktop-workflows.md)

### 自动选择游戏资讯和计算工具

[游戏来源手册](game-knowledge/source-handbook.md) 覆盖随附 70 款游戏。有文本公告和文章时优先用搜索，需切换选项、输入数值或运行模拟时可选浏览器。游戏对话「允许按需查公开资料」开启时，确认发送本轮对话即可授权该轮联查。程序最多接受两个当前游戏的来源编号，交互站点最多一个。关闭该选项时仍可推荐手册里列出的入口。

搜索用已有的 `ICT_BRAVE_SEARCH_KEY`，审核沿用网页审核或现有搜索审核配置。浏览器按 [独立安装说明](browser-tool.md) 设置。搜索只拿游戏名与公共主题。交互计算只拿本轮用户明确写出的受支持字段。对话历史、记忆和截图仍由原对话模块管理。原神与鸣潮的理论 DPS 工具需要足够的队伍、配置、敌人和循环条件，无法通过网页操作验证的结果应用实际限制说明。

程序可把审核通过的版本、活动和赛程摘要按游戏追加到本机手册的 `updates` 章节，附实际来源与查阅时间。随附手册正文继续可用。冷门游戏有了独立研究实例提交的新手册后，会自动将发布附带的公开来源加入搜索候选。

### 交给 Dot 的 Windows 验收

1. 在已连接且运行游戏的 Windows 电脑上启动助手。用窗口或无边框模式绑定并截图，查看图库的来源和分辨率，打开浮窗图库，检查是否抢走焦点。
2. 在独占全屏用快捷键重试。出现整屏确认时先拒绝一次，核对图库无新增。再次确认后先切到别的窗口按键，核对没有把桌面入库。最后回到原游戏与显示器完成一次。双屏时核对输出设备。
3. 通过浮窗打开聊天，核对进程识别和手册，再手动切到不同游戏核对历史与截图范围。用不含个人信息的测试截图，确认发送后问画面上实际可见的内容。试一次取消发送，以及一次取消记忆写入。再审阅并保存一条记忆，重启助手，通过记忆 ID 回看证据。记录 Windows 版本、游戏、显示模式、捕获来源和失败提示。

## 先做的用户流程

1. 打开游戏，助手在本机识别前台窗口，使用进程名识别游戏并加载对应手册，个人记忆统一检索。用户可锁定一个窗口，避免切到攻略、启动器或聊天框后拍错对象。
2. 小悬浮框提供「对话」和「截图」两个入口。截图也有可改的快捷键，即使小框不可见仍可尝试获取当前绑定目标的一帧。
3. 抓到有效新帧后先无损或按原截图格式保存。显示缩略图和保存状态。玩家可以直接围绕这张图问问题，也可要求 AI 写成该游戏的个人记忆。
4. AI 根据游戏规则和当前证据推理。缺少字段时问最关键的一项。已保存的原图可按 ID 回看，模型只在被授权时收到相关图片。

## 1. 截图 API

| 方式 | 捕获对象与适用情况 | 具体边界 |
|---|---|---|
| **Windows Graphics Capture (WGC) 按窗口** | 通过系统选择器，或 Windows 10 1903 起用 `IGraphicsCaptureItemInterop::CreateForWindow(HWND)` 锁定真实游戏渲染窗口。以 `Direct3D11CaptureFramePool` 收帧。选择窗口通常可以隔离挡在前面的其他独立窗口。 | 目标窗口如果最小化、重建、停止呈现或禁止捕获，可能无法得到有效新帧。它捕获窗口的合成结果，游戏自己绘制的 HUD 或已经画入游戏画面的覆盖层仍在像素里。去 HUD 优先使用该游戏的摄影模式。 [微软 CreateForWindow](https://learn.microsoft.com/windows/win32/api/windows.graphics.capture.interop/nf-windows-graphics-capture-interop-igraphicscaptureiteminterop-createforwindow) · [微软 WGC](https://learn.microsoft.com/en-us/windows/apps/develop/media-authoring-processing/screen-capture) · [OBS 窗口捕获](https://obsproject.com/kb/window-capture-sources) |
| **DXGI Desktop Duplication（显示器抓取）** | `IDXGIOutput1::DuplicateOutput`，支持时用 `IDXGIOutput5::DuplicateOutput1`，按游戏所在输出设备取帧。可测试需要捕获的独占全屏 DirectX 场景，后者可保留支持的全屏交换链格式。 | 返回的是显示器输出。裁切只能缩小范围，覆盖窗口仍可能进入截图。在目标游戏确实可见、处于预期显示器、用户已同意扩大捕获范围时使用。全屏、模式或会话切换可能使 `AcquireNextFrame` 返回 `DXGI_ERROR_ACCESS_LOST`，此时释放旧捕获状态并重新绑定。受保护内容或不支持的桌面模式需要明确失败状态。 [桌面复制](https://learn.microsoft.com/en-us/windows/win32/direct3ddxgi/desktop-dup-api) · [DuplicateOutput1](https://learn.microsoft.com/en-us/windows/win32/api/dxgi1_5/nf-dxgi1_5-idxgioutput5-duplicateoutput1) · [AcquireNextFrame](https://learn.microsoft.com/en-us/windows/win32/api/dxgi1_2/nf-dxgi1_2-idxgioutputduplication-acquirenextframe) |
| **游戏或平台截图导入** | 用户通过游戏原生截图键、平台截图功能或其已有截图取得图片，再用导入按钮放入同一库。 | 适合 WGC / DXGI 在指定游戏或配置上失败时。导入保留原图和出处，时间、窗口及版本未知时明确标记。 [Xbox Game Bar](https://learn.microsoft.com/en-us/xbox/game-bar/) |
| **GDI `BitBlt` / `PrintWindow`** | 桌面兼容诊断参考。`PrintWindow` 需要目标应用对 `WM_PRINT` 等消息提供绘制。 | 快速原型也避免把它当现代游戏通用来源。可用性随渲染路径变化。 [PrintWindow](https://learn.microsoft.com/en-us/windows/win32/api/winuser/nf-winuser-printwindow) · [BitBlt](https://learn.microsoft.com/en-us/windows/win32/api/wingdi/nf-wingdi-bitblt) |

工程验收应记录捕获后端、帧时间、分辨率和状态。按钮按下后等目标的新帧，有限超时；黑屏或超时标记为可疑或失败，纯暗场景保留重试或手动保存选项。显式记录 `ContentSize`，分辨率、显示器或设备变化时重建捕获资源。HDR 场景用适配的浮点像素管线保留色域信息，按用户选项输出原始支持格式或色调映射的 SDR。多个 GPU 的机器要验证捕获设备与输出适配器匹配。 [微软 WGC](https://learn.microsoft.com/en-us/windows/apps/develop/media-authoring-processing/screen-capture) · [DuplicateOutput](https://learn.microsoft.com/en-us/windows/win32/api/dxgi1_2/nf-dxgi1_2-idxgioutput1-duplicateoutput)

### 用进程挑游戏，用 HWND 锁定画面

- 本机通过 `EnumWindows`、`GetForegroundWindow` 枚举候选与前台，通过 `GetWindowThreadProcessId` 和 `QueryFullProcessImageNameW` 得到进程与可执行文件。过滤启动器、助手自身、不可见空窗，优先已绑定或用户已选的主渲染窗口。 [枚举](https://learn.microsoft.com/en-us/windows/win32/api/winuser/nf-winuser-enumwindows) · [前台](https://learn.microsoft.com/en-us/windows/win32/api/winuser/nf-winuser-getforegroundwindow) · [窗口 PID](https://learn.microsoft.com/en-us/windows/win32/api/winuser/nf-winuser-getwindowthreadprocessid) · [进程路径](https://learn.microsoft.com/en-us/windows/win32/api/winbase/nf-winbase-queryfullprocessimagenamew)
- UI 或本机模型可根据进程名与窗口标题推荐候选，宿主只对用户已许可的候选 ID 执行。AI 从工具得到 `target_id` 与必要显示信息，不依赖直接传入系统句柄。捕获前再次校验窗口与进程绑定，目标重启或切换后更新。快捷按钮被点击时使用已锁定的游戏，以免误抓助手刚成为前台的窗口。
- 窗口级捕获和显示器级捕获的范围不同。切到显示器备选模式时 UI 明确显示目标及风险范围，用户确认后才取帧。受保护目标、赛事明令限制的场景和无可见输出的窗口用相应状态解释，不尝试规避限制。

## 2. 游戏上方的小悬浮框

| 场景 | 方案 |
|---|---|
| 普通窗口 / 无边框全屏 | 助手独立进程创建小型顶层窗口，用 `HWND_TOPMOST`、`SWP_NOACTIVATE`、`WS_EX_NOACTIVATE` 控制层级和焦点。跟随游戏窗口所在显示器及 DPI，按实际窗口边界定位。最小模式只显示状态和入口。游戏不在前台或目标关闭时隐藏，防止覆盖别的应用。 [置顶与激活](https://learn.microsoft.com/en-us/windows/win32/api/winuser/nf-winuser-setwindowpos) · [窗口扩展样式](https://learn.microsoft.com/en-us/windows/win32/winmsg/extended-window-styles) · [DWM 窗口属性](https://learn.microsoft.com/en-us/windows/win32/api/dwmapi/nf-dwmapi-dwmgetwindowattribute) |
| 游戏锁鼠标 / 玩家正在操作 | 被动状态可设鼠标穿透，用户按快捷键进入交互模式，或直接触发截图。点击对话框时单独进入可输入的状态。通过 `RegisterHotKey` 注册用户可修改的组合键，报告冲突并提供托盘入口。 [Layered Window](https://learn.microsoft.com/en-us/windows/win32/winmsg/window-features) · [全局快捷键](https://learn.microsoft.com/en-us/windows/win32/api/winuser/nf-winuser-registerhotkey) |
| 独占全屏或普通置顶不稳定 | Microsoft DXGI 的呈现路径可能绕过或切换桌面合成。普通顶层窗口无法保证显示。优先保留快捷截图和第二屏/托盘界面，用户也可选择无边框模式。Xbox Game Bar 支持注册和固定第三方 Widget，可作为 Windows 系统级增强路线，需单独验证具体游戏和独占模式。 [DXGI Flip Model](https://learn.microsoft.com/windows/win32/direct3ddxgi/dxgi-flip-model) · [Game Bar Widget](https://learn.microsoft.com/en-us/xbox/game-bar/) · [Widget 固定](https://learn.microsoft.com/en-us/xbox/game-bar/guide/pkg-manifest) |
| 截图只要游戏，不要助手面板 | WGC 的目标是游戏 HWND。显示器兜底先临时隐藏助手面板，再等下一帧；Windows 10 2004 起可对助手**自己**的顶层窗口设置 `WDA_EXCLUDEFROMCAPTURE`，它依赖合成和具体捕获路径，需要回查实图。 [捕获排除](https://learn.microsoft.com/en-us/windows/win32/api/winuser/nf-winuser-setwindowdisplayaffinity) |

保留普通置顶、系统 Widget、快捷键与独立窗口回退三条能力。单机、合作和竞技游戏分别验证。竞技场景优先提供训练、用户主动截图及赛后分析；对局内功能按各游戏和赛事规则检查。

## 3. 截图入库与按游戏加载

- **稳定游戏标识**：`game_id` 独立于 HWND、PID 与进程名。登记可执行文件名别名；多区服、渠道或同名进程可再用本机路径、发行商信息和用户确认区分。启动器和游戏本体分开登记，无法确定的进程呈现选择界面。
- **原图记录**：SQLite 的 `game_captures` 至少包含 `capture_id`、`game_id`、UTC 时间、捕获/导入来源、窗口绑定标识、图片编码、像素尺寸、原图 BLOB、哈希和可选缩略图。图像和元数据在同一事务写入。应用在保存成功后才显示完成。相册预览走缩略图，按 ID 打开原图。
- **截图记忆**：模型总结可见的角色、数值、界面状态、用户意图、操作和结果，区分可见、推断、待确认。将 `capture_id` 作为证据关联到记忆。不需要为每次截图立即调用模型。用户要么只保存图，要么在提问或总结时写入游戏专属记忆。只向获得授权的模型发送选定截图或必要裁切，默认图库在本机。
- **库的组织**：物理上可以使用同一个本地 SQLite 文件，按 `game_id` 隔离个人记忆与证据，过滤在向量匹配前生效。打开助手后从确认的游戏窗口加载默认库，切换游戏时避免前一游戏的内容残留进新的会话。AI 可以在宿主管控下创建游戏库、补记或更正个人笔记。公共游戏机制以独立的版本化知识包提供。
- **可测工作流**：用户点击截图 → 绑定窗口取一张 → SQLite 写原图 → 相册可回看 → 让 AI 总结成一条带证据指针的记忆 → 下次启动同一游戏默认能查到。这个闭环也验证游戏识别和误混库。

## 4. 游戏数值知识库的起始结构

| 层 | 先保留的字段 |
|---|---|
| 通用游戏特征 | 游戏类型、典型界面、可见/不可见输入、资源单位、目标条件、版本敏感项、证据要求和拒绝猜测规则 |
| 游戏规则包 | `game_id`、版本/服务器、术语及别名、公式或规则来源、单位、支持的玩法、截图字段位置例子、更新日期 |
| 玩家状态 | 队伍、装备、技能、偏好、目标、个人任务和实战记录；字段可关联截图与记录时间 |
| 计算模块 | 输入校验、固定游戏公式、阶段／循环时间、条件分支、结果和误差解释。大模型抽取与提问，确定性计算器给数值 |

**原神和鸣潮**先走「全队循环估算」。输入队伍、等级/技能、命座或共鸣链、武器和装备、敌人配置、循环操作与耗时。输出总伤害、整队每秒伤害、角色占比、循环表以及关键假设。用装备、面板、队伍页的多张截图补配置。未观察到的命中次数、敌人抗性、增益覆盖和耗时要确认或做情景范围。实战复盘的证据与模拟场景分开记录。 [KQM 循环机制](https://keqingmains.com/misc/team-building/) · [gcsim](https://docs.gcsim.app/)

其余类型调研见 [动作与角色养成](game-assistant-research/rpg.md)、[策略与模拟](game-assistant-research/strategy.md)、[竞技与练习](game-assistant-research/competitive.md)。

## 5. 优先真机验证

| 用例 | 要检查的现象 |
|---|---|
| 原神和鸣潮，窗口 / 无边框 / 游戏提供的全屏模式 | 是否绑定真实渲染窗，遮挡和助手面板是否进入捕获，游戏收到输入后是否因小框失焦 |
| 一个 DX11 和一个 DX12 游戏 | 是否能获得有效新帧，Alt+Tab、改分辨率、重开程序后是否正确恢复 |
| 双屏、不同 DPI 或 HDR | 目标显示器、坐标、颜色、窗口尺寸和录入的元数据是否一致 |
| 目标最小化、截图失败或设置不允许捕获 | 是否显示可操作的失败原因、目标选择或导入入口 |
| 截图入库与多游戏切换 | 原图可回看，图片与正确的游戏绑定，关游戏重启后库保持隔离，快捷键冲突可恢复 |

记录各模式成功次数、首帧等待、保存时间、截图是否混入其他窗口，以及悬浮框是否导致失焦。当前没有 Windows 真机实测数据。

## 6. 可复用的截图样例

[公开截图样例索引](game-assistant-research/screenshots.md) 收录来自 Steam 与 Epic Games Store 的 15 张媒体样例，覆盖 12 款游戏。索引包含出处、画面类型及可测试的识图任务。素材用于选择截图输入与标注字段，真实捕获兼容性需按第 5 节测试。

## 7. 游戏手册按需加载

随附资料在 [游戏知识手册目录](game-knowledge/README.md)。助手先读取已确认游戏的章节索引，随后按问题加载一章或相应的数值附录。缺少本游戏资料时，类型手册指导信息采集，并提示查证游戏当前版本。长玩冷门游戏可以通过后台研究生成本机手册，核验后替换本机覆盖版本。公开手册和个人游戏记忆继续按用途分别查询。 [生命周期与接入](game-knowledge/lifecycle.md)
