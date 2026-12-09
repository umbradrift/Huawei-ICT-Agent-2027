# Windows 电脑助手系统接口调研

日期 2026-12-09（北京时间）。范围为 Windows 11 桌面助手的文件管理接口，以及后续电脑操作模块常用的接口。产品建议、文档确认的行为和待真机验证项分别标明。

## 方案摘要

- 基础文件执行层用标准用户身份运行在 Windows 本机。文件名和路径搜索走 **Windows Search 索引优先、指定目录遍历兜底**。已知文件名同时走精确匹配。找到后用 **Shell** 打开或选中文件，用 **IFileOperation** 做用户可见的批量整理。
- 微软已有 **File Explorer MCP**。可作为支持机型上的增强后端，也可参考它的工具划分。文档仍有预发布提示。首版使用稳定的 Win32 和 Shell 接口就能覆盖找回文件、定位、打开和基本整理。
- 云端智能体处理意图和候选选择，本机执行器负责路径解析、授权检查、原生调用、错误归因和回读核验。记忆提供原文件名、版本、日期、回执等线索。实时存在性和可打开状态由本机确认。

## 1. Windows 原生的 Agent 接口

| 接口 | 官方文档确认的能力 | 对本项目的意义 |
|---|---|---|
| File Explorer MCP | 公开参考工具含 `search_files`、`get_file_details`、`get_directories`、`read_file`、`read_text_file`、`create_directory`、`create_text_file`、`edit_text_file`、`move_file`、`zip_folder`、`unzip_folder`。文档描述常见个人目录和公共目录，并要求用户明确授予文件访问。Copilot+ PC 的搜索可能包括自然语言语义搜索。公开示例列表未列出独立的复制、删除、恢复工具。实际工具与参数用 MCP 工具发现核对。 | 可以减少后端适配，但需实测目标 Windows 设备的工具集合、可访问路径、读取格式和策略。课业文件可能在自定义盘符，不能从文档推定覆盖。 [微软工具列表](https://learn.microsoft.com/en-us/windows/ai/mcp/file-connector) |
| MCP on Windows / On-device Agent Registry | ODR 为本地与远程 MCP 服务提供发现、连接及管理。官方宿主快速入门列出 Windows build **26220.7262 或更高**和包身份要求，并注明包身份在公开预览中暂未强制。系统还有 Settings connector。 | Windows 构建号、更新通道、包身份、是否启用、用户授权分别检测。AgentArts 即使接入 MCP，也需要可到达本机的执行桥接，才能操作这台电脑的 C 盘或 D 盘。 [ODR 概览](https://learn.microsoft.com/en-us/windows/ai/mcp/overview) · [宿主快速入门](https://learn.microsoft.com/en-us/windows/ai/mcp/quickstart-mcp-host) |
| App Actions on Windows | 有包身份的 App 可以注册带类型的动作，支持 URI 激活或 COM `IActionProvider`。 | 后续可把我们的“找回文件”或“整理预览”暴露给 Windows 的发现与工作流体验。它的角色是发布应用提供的动作。 [App Actions](https://learn.microsoft.com/en-us/windows/ai/app-actions/) |
| App Content Search / Windows AI APIs | App Content Search 索引应用提交的内容。微软列为受限功能，稳定 SDK 从 2.5.1 提供，需核对令牌与最低系统条件。系统 AI 的 OCR、语音、图像与推理能力各有设备、地区和 SDK 门槛。 | 可评估专用内容或 OCR 增强。通用磁盘搜索第一版走 Windows Search 和目录遍历。 [App Content Search](https://learn.microsoft.com/windows/ai/apis/app-content-search) · [Windows AI APIs](https://learn.microsoft.com/en-us/windows/ai/apis/) |

## 2. 文件操作接口对照

| 场景 | Windows 接口 | 工程含义及边界 |
|---|---|---|
| 快速搜文件名、日期、扩展名与索引内容 | Windows Search，OLE DB，`SystemIndex`，`SCOPE`、`DIRECTORY`、`CONTAINS` | 按选定位置查询，结果可带回路径和元数据。索引设置、格式过滤器和更新延迟影响召回。空结果要继续在授权目录找。由程序构造查询和转义用户值。 [Windows Search SQL](https://learn.microsoft.com/en-us/windows/win32/search/-search-sql-windowssearch-entry) · [目录范围](https://learn.microsoft.com/en-us/windows/win32/search/-search-sql-from) · [索引设置](https://support.microsoft.com/en-us/windows/experience/performance-optimization/search-indexing-in-windows) |
| 搜索未索引目录、移动盘、自定义路径 | `FindFirstFileExW` / `FindNextFileW`，或语言标准库的目录迭代器 | 采用限定范围、可取消的遍历；先过滤文件名和扩展名，再检查日期和大小。目录权限或盘符不可达时回传部分结果和跳过原因。 [Win32 文件操作列表](https://learn.microsoft.com/en-us/windows/win32/FileIO/file-management-functions) |
| 获取桌面、下载、文档、图片位置 | `SHGetKnownFolderPath`，`FOLDERID_Downloads` 等 | 在当前用户上下文解析已知目录，适配重定向、本地化和 OneDrive 下位置变化。 [Known Folders](https://learn.microsoft.com/en-us/windows/win32/api/shlobj_core/nf-shlobj_core-shgetknownfolderpath) |
| 精确判断当前文件及路径 | `CreateFileW`、`GetFileInformationByHandleEx`、`FILE_ID_INFO`、`GetFinalPathNameByHandleW` | 在支持的文件系统上用卷标识加文件 ID 辨认两份句柄是否指向同一文件。ID 与路径、修改时间一起作为执行前校验线索。跨卷复制、恢复后要重新确认，SMB 路径解析失败需如实报告。 [打开句柄](https://learn.microsoft.com/en-us/windows/win32/api/fileapi/nf-fileapi-createfilew) · [文件标识](https://learn.microsoft.com/en-us/windows/desktop/api/winbase/ns-winbase-file_id_info) · [实际路径](https://learn.microsoft.com/en-us/windows/win32/api/fileapi/nf-fileapi-getfinalpathnamebyhandlew) |
| 读写字节和内容提取 | `ReadFile`、`WriteFile`，语言标准库的流 API，格式解析器；索引内容用 `IFilter` 体系 | 文本读取需限制类型、体积和编码。PDF、Office、压缩包交给明确的格式处理器。PDF 渲染用 `Windows.Data.Pdf`，文本抽取或扫描件 OCR 单独处理。文件修改时间不能证明曾提交。 [文件 I/O](https://learn.microsoft.com/en-us/windows/win32/FileIO/file-management-functions) · [过滤处理程序](https://learn.microsoft.com/en-us/windows/win32/search/-search-ifilter-conceptual) · [PDF 渲染](https://learn.microsoft.com/en-us/uwp/api/windows.data.pdf.pdfdocument) |
| 文件属性、图片缩略图与 EXIF | `IPropertyStore`、`IShellItemImageFactory`、Windows Imaging Component（WIC） | 可读取 Shell 属性和缩略图，照片归档可读拍摄日期，并为缺少拍摄时间的图保留待确认状态。 [属性系统](https://learn.microsoft.com/en-us/windows/win32/api/propsys/nn-propsys-ipropertystore) · [缩略图](https://learn.microsoft.com/en-us/windows/win32/api/shobjidl_core/nn-shobjidl_core-ishellitemimagefactory) · [WIC](https://learn.microsoft.com/en-us/windows/win32/wic/-wic-about-windows-imaging-codec) |
| 建文件夹、建新文件 | `CreateDirectoryW`、`CreateFileW` 的 `CREATE_NEW` | 新建和覆盖拆成两种操作。目标已存在时返回冲突，供上层决定改名、跳过或是否另行确认覆盖。 [文件管理](https://learn.microsoft.com/en-us/windows/win32/FileIO/file-management-functions) · [CreateFileW](https://learn.microsoft.com/en-us/windows/win32/api/fileapi/nf-fileapi-createfilew) |
| 复制文件或目录树 | `CopyFile2` / `CopyFileExW`，Shell `IFileOperation::CopyItems` | 前者适合自己掌控进度、取消和错误。后者适合有 Explorer 交互的多项操作。目录树和重解析点策略需要产品定义。Robocopy 可作为后续受控批量复制后端，复制规则、参数和退出状态由程序解释。 [CopyFile2](https://learn.microsoft.com/en-us/windows/win32/api/winbase/nf-winbase-copyfile2) · [IFileOperation](https://learn.microsoft.com/en-us/windows/win32/api/shobjidl_core/nn-shobjidl_core-ifileoperation) · [Robocopy](https://learn.microsoft.com/en-us/windows-server/administration/windows-commands/robocopy) |
| 改名、移动 | `IFileOperation::RenameItem` / `MoveItems`，`MoveFileExW`，句柄重命名 `FileRenameInfo` | 跨卷文件移动可能是复制后删除。微软明确指出 `MOVEFILE_COPY_ALLOWED` 在复制成功、源无法删除时仍可返回成功。逐项核对目标存在且源是否留存，给出可读的实际结果。 [MoveFileExW](https://learn.microsoft.com/en-us/windows/win32/api/winbase/nf-winbase-movefileexw) · [句柄更新](https://learn.microsoft.com/en-us/windows/win32/api/fileapi/nf-fileapi-setfileinformationbyhandle) |
| 更新文件、保留备份 | 临时文件加目标目录内替换，`ReplaceFileW` 提供备份文件名参数 | 替换前核对目标版本。具体替换、备份和失败语义按支持的文件系统验证。操作日志记录实际落盘路径。 [ReplaceFileW](https://learn.microsoft.com/en-us/windows/win32/api/winbase/nf-winbase-replacefilew) |
| 回收、撤销、永久删除 | `IFileOperation::DeleteItems`、`FOFX_RECYCLEONDELETE`、`FOFX_ADDUNDORECORD`，永久删除接口 `DeleteFileW` / `RemoveDirectoryW` | 用 Shell 回收路径执行用户授权的删除。根据实际结果区分回收、取消、失败；回收不可用时停止并提示。Shell 撤销与会话有关，可逆整理还应保存逐项操作记录并验证冲突。网络盘、U 盘及回收站恢复行为待真机验证。 [Shell 操作标志](https://learn.microsoft.com/en-us/windows/win32/api/shobjidl_core/nf-shobjidl_core-ifileoperation-setoperationflags) · [取消状态](https://learn.microsoft.com/en-us/windows/win32/api/shobjidl_core/nf-shobjidl_core-ifileoperation-getanyoperationsaborted) · [逐项进度](https://learn.microsoft.com/en-us/windows/win32/api/shobjidl_core/nn-shobjidl_core-ifileoperationprogresssink) |
| 用户选择文件或授权目录 | `IFileOpenDialog`、`IFileSaveDialog`，Windows App SDK `Microsoft.Windows.Storage.Pickers` | 文件选择器适合让用户扩展搜索范围。封装身份、WinRT capability 和应用实际访问权限按所选 UI 路线核对。标准桌面进程依照当前账户权限访问。 [Common Item Dialog](https://learn.microsoft.com/en-us/windows/win32/shell/common-file-dialog) · [桌面选择器](https://learn.microsoft.com/en-us/windows/windows-app-sdk/api/winrt/microsoft.windows.storage.pickers) · [应用能力](https://learn.microsoft.com/windows/apps/package-and-deploy/app-capability-declarations) |
| 打开文件、定位、读取 Explorer 选择 | `ShellExecuteExW`、`SHOpenFolderAndSelectItems`、`IFolderView2::GetSelection` | 用已核验的对象打开受支持文档，或直接点亮资源管理器中的那份文件。后续接“帮我整理我选中的这些”。不同窗口和多标签页的活动选择需要真机核对。 [打开](https://learn.microsoft.com/en-us/windows/win32/api/shellapi/nf-shellapi-shellexecuteexw) · [定位](https://learn.microsoft.com/en-us/windows/win32/api/shlobj_core/nf-shlobj_core-shopenfolderandselectitems) · [选择](https://learn.microsoft.com/en-us/windows/win32/api/shobjidl_core/nf-shobjidl_core-ifolderview2-getselection) |
| 监听文件变化、增量缓存 | `ReadDirectoryChangesW` 或 .NET `FileSystemWatcher`；规模更大时研究 USN Change Journal | 通知适合标记缓存失效。缓冲区溢出可能丢事件，需重扫相应范围。USN 是卷级日志，按卷和权限探测并做断点恢复。 [目录变更](https://learn.microsoft.com/en-us/windows/win32/api/winbase/nf-winbase-readdirectorychangesw) · [.NET Watcher](https://learn.microsoft.com/en-us/dotnet/api/system.io.filesystemwatcher) · [USN 日志](https://learn.microsoft.com/en-us/windows/win32/fileio/change-journals) |
| 云同步占位、网络盘、可移动盘 | Cloud Files API、`CfGetPlaceholderStateFromAttributeTag`、`CfHydratePlaceholder`、卷管理 API | 搜到占位文件可以先返回元数据。打开内容可能取回文件，执行前记录在线与本地状态。网络盘或移动盘离线时返回可重试状态。云盘历史版本属于具体提供商能力。 [占位状态](https://learn.microsoft.com/en-us/windows/win32/api/cfapi/nf-cfapi-cfgetplaceholderstatefromattributetag) · [取回内容](https://learn.microsoft.com/en-us/windows/win32/api/cfapi/nf-cfapi-cfhydrateplaceholder) · [卷管理](https://learn.microsoft.com/en-us/windows/win32/fileio/volume-management-functions) |
| 文件占用、访问权限、长路径与链接 | 句柄共享模式、Restart Manager `RmGetList`、文件访问权限、重解析点 | 区分无权限、文件被占用、链接重定向、路径或共享不可达。受控范围用实际句柄路径复核；枚举遇连接点不盲目递归。长路径支持随 API 与应用配置变化。 [访问权限](https://learn.microsoft.com/en-us/windows/win32/fileio/file-security-and-access-rights) · [文件占用](https://learn.microsoft.com/en-us/windows/win32/api/restartmanager/nf-restartmanager-rmgetlist) · [重解析点](https://learn.microsoft.com/en-us/windows/win32/fileio/reparse-points) · [长路径](https://learn.microsoft.com/en-us/windows/win32/fileio/maximum-file-path-limitation) |
| 压缩、解压、备份与版本恢复 | `System.IO.Compression.ZipFile`、MCP 的 ZIP 工具、Volume Shadow Copy Service（VSS） | ZIP 解压到选定目标，控制条目数和膨胀体积。VSS 面向卷快照场景，其历史内容取决于已有快照和访问条件。普通整理的可逆性先用操作记录和备份文件实现。 [ZIP 解压](https://learn.microsoft.com/en-us/dotnet/api/system.io.compression.zipfile.extracttodirectory) · [VSS](https://learn.microsoft.com/en-us/windows/win32/vss/volume-shadow-copy-service-portal) |
| 可选第三方文件名索引 | Everything SDK 的本地 IPC | 用户已安装并允许访问时可作为加速后端，实际按路径的权限筛选和结果验证仍在本机执行器里做。 [voidtools SDK](https://www.voidtools.com/en-us/support/everything/sdk/) |

**批量整理验收口径。** Shell 的 `PerformOperations` 返回成功仍可能有取消或部分结果。执行器同时记录 `GetAnyOperationsAborted`、逐项进度回调和执行后状态。批量复制或移动报告每项是完成、跳过、取消、冲突还是失败，已存在的目标不自动覆盖。 [微软取消状态说明](https://learn.microsoft.com/en-us/windows/win32/api/shobjidl_core/nf-shobjidl_core-ifileoperation-getanyoperationsaborted)

## 3. 后续电脑助手接口

| 模块 | 接口及可做的功能 | 依赖与边界 |
|---|---|---|
| 启动应用、打开系统设置 | `ShellExecuteExW`、`Launcher.LaunchUriAsync`、`IApplicationActivationManager`、`ms-settings:` | 打开支持的程序和具体设置页。URI 能否直接修改设置由官方协议或专用接口决定。 [URI 启动](https://learn.microsoft.com/en-us/windows/apps/develop/launch/launch-default-app) · [设置 URI](https://learn.microsoft.com/en-us/windows/apps/develop/launch/launch-settings) · [应用激活](https://learn.microsoft.com/en-us/windows/win32/api/shobjidl_core/nn-shobjidl_core-iapplicationactivationmanager) |
| 操作应用界面 | UI Automation，`IUIAutomation`，`Invoke`、`Value`、`Selection`、`Text`、`Window` 等控件模式 | 识别按钮与编辑框，读取状态并操作。依赖应用提供可访问性树。工作线程按微软建议使用独立 MTA；坐标辅助才用 `SendInput`，后者受 UIPI 限制。 [控件模式](https://learn.microsoft.com/en-us/windows/win32/winauto/uiauto-controlpatternsoverview) · [线程模型](https://learn.microsoft.com/en-us/windows/win32/winauto/uiauto-threading) · [SendInput](https://learn.microsoft.com/en-us/windows/win32/api/winuser/nf-winuser-sendinput) |
| 看用户指定的窗口 | `Windows.Graphics.Capture`、`GraphicsCapturePicker` | 系统选择器让用户指定窗口或屏幕。适合截图、看报错和视觉辅助，需验证捕获支持及应用限制。 [系统捕获](https://learn.microsoft.com/en-us/windows/apps/develop/media-authoring-processing/screen-capture) |
| 剪贴板与通知 | Win32 Clipboard API、Windows App SDK `AppNotificationManager` | 用户明确操作时粘贴文本或文件列表，汇报批量任务完成并提供打开按钮。按适配方案验证运行会话与打包方式。 [剪贴板](https://learn.microsoft.com/en-us/windows/win32/dataxchg/clipboard) · [通知](https://learn.microsoft.com/en-us/windows/apps/develop/notifications/app-notifications/) |
| 设备和软件诊断 | WMI/CIM、`Get-CimInstance`、Windows Event Log `EvtQuery`、Service Control Manager 查询 | 可读取硬件、进程、驱动相关信息、服务和近时段错误。按问题只拉所需记录，返回证据来源、时间和权限状态。 [WMI](https://learn.microsoft.com/en-us/windows/win32/wmisdk/wmi-start-page) · [CIM](https://learn.microsoft.com/en-us/powershell/module/cimcmdlets/get-ciminstance) · [事件日志](https://learn.microsoft.com/en-us/windows/win32/wes/windows-event-log) · [服务管理](https://learn.microsoft.com/en-us/windows/win32/services/service-control-manager) |
| 一键打印排查 | Print Spooler API、`EnumPrinters`、`EnumJobs`；专用打印界面和 IPP | 先做打印机和队列诊断，提供开打印设置、定位卡住任务等操作。取消队列或更改默认打印机单独处理。 [Spooler](https://learn.microsoft.com/en-us/windows/win32/printdocs/print-spooler-api) |
| 网络、音量与电池 | IP Helper `GetAdaptersAddresses`、Core Audio `IAudioEndpointVolume`、Power Management API | 读取网卡和 IP、检查声音设备音量、查询电源状态。每个修改动作独立授权，适合后续打包成小白能理解的一键诊断。 [网络](https://learn.microsoft.com/en-us/windows/win32/api/iphlpapi/nf-iphlpapi-getadaptersaddresses) · [音频](https://learn.microsoft.com/en-us/windows/win32/coreaudio/endpointvolume-api) · [电源](https://learn.microsoft.com/en-us/windows/win32/power/power-management-portal) |
| 定时任务 | Task Scheduler COM API | 可在用户上下文安排明确的整理或备份任务，任务要可查看、停用和删除。 [Task Scheduler](https://learn.microsoft.com/en-us/windows/win32/taskschd/task-scheduler-start-page) |

产品的调用顺序建议为 **应用公开 API → Windows 专用 API → UI Automation → 在用户指定窗口内做视觉辅助**。例如查打印队列读 Spooler，打开音量设置走 URI，依据具体软件对话框操作才需要 UI Automation。浏览器页面内选择与内容提取可优先使用浏览器或网站提供的接口。

## 4. 第一条可开发链路与工具边界

场景：用户说“找回我上次真正提交的数电实验报告”。

1. 记忆模块输出已提交版本、文件名、时间、回执的已确认线索。用户新稿和已提交的旧稿都存在时，以提交证据区分。
2. 本机 `search_files` 接收用户授权范围、精确文件名或名字词组、后缀、时间窗和结果上限。先查授权范围内精确路径与索引。索引漏查时遍历相同范围。合并后用本机信息回读复核。
3. 返回候选 ID、显示路径、文件名、大小、修改时间、匹配理由，以及在线占位等状态。用户可直接打开，或去资源管理器定位。尚有歧义时由助手询问一个能区分的线索。
4. 执行器以本次候选 ID 换取本机路径，调用 `reveal_file` 或 `open_document`。执行前重新检查路径与权限。文件路径、记录内容或文档里的文字作为数据，不作为工具指令。

| 第一阶段工具 | 最小输入 | 主要返回 |
|---|---|---|
| `list_search_roots` | 当前用户已授权范围 | 用户可读名称、根目录 ID、可访问状态 |
| `search_files` | 根目录 ID、文件名/后缀、时间范围、上限 | 候选 ID、元数据、索引或遍历来源、部分结果状态 |
| `get_file_details` | 候选 ID | 最新文件属性、是否已移动或丢失、是否为云占位 |
| `reveal_file` | 候选 ID | 打开资源管理器并选中文件的状态 |
| `open_document` | 候选 ID | 交给默认应用的结果 |
| 后续 `plan_file_changes` / `apply_file_changes` | 文件 ID、动作、目的地、用户确认的计划 ID | 预览、逐项实际结果和适用的恢复线索 |

本机用普通账户和用户已选的目录执行，允许目录按稳定标识管理。遇 UNC、重解析点与长路径时，执行前核验真实对象和访问范围。文件全文按产品场景单独授权，单纯找文件可以只传少量候选的元数据。复用现有记忆 SQLite 和流程接口，Windows 系统层放在可替换的适配器里，项目语言与桌面框架仍可分开选择。PowerShell 可用于开发诊断，面向模型的操作接口应保持类型化。

## 5. 验证安排

- **Linux 可验证**：工具参数、固定搜索范围、模拟目录遍历、同名版本排序、候选去重、并发变化、覆盖策略和部分故障返回。Windows 原生能力走接口模拟。
- **Windows CI 可验证**：普通本地临时目录的搜索兜底及文件操作。用 Windows runner 测 Unicode、长路径、锁文件、链接、实际文件 ID 和操作后状态。是否有 Windows Search 服务与索引覆盖，根据环境探测。 [GitHub Actions runner](https://docs.github.com/en/actions/how-tos/write-workflows/choose-where-workflows-run/choose-the-runner-for-a-job)
- **真实交互式 Windows 11 待验证**：已知目录重定向、Explorer 定位与多标签选择、回收站和撤销、OneDrive 占位、U 盘和网络盘、权限失败、打印机与 UI Automation、ODR/MCP 可用性。验收时采集 Windows build、包身份、启用状态、访问授权和实际返回的工具列表。

这轮完成文档验证与接口选型。原生跑通、目标系统覆盖率以及实测耗时留给实现阶段。
