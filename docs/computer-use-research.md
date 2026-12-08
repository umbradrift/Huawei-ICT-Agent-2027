# 54 个电脑交互痛点与智能体选题

调研日期 2026-12-09（北京时间）。以日常使用 Windows、浏览器和办公软件的人为主，优先考虑不熟悉文件路径、账号、权限、设备与系统设置的人。小白是按任务划分的。一位会打游戏或会写作业的人，也可能完全看不懂打印队列和云同步状态。

## 先看这八个方向

| 方向 | 小白看到的入口 | 固定流程最难覆盖的部分 | 首轮用什么证伪 |
| --- | --- | --- | --- |
| [交作业前检查](#07-交作业前检查--优先)（07 + 08 + 09） | 帮我确认这份交得对 | 任务要求分散在文字、截图与附件里，正确版本也可能藏在同名文件中。需要把证据对应到任务，再验证最终文件 | 对照平台原生上传＋人工检查。放入错课、旧版、漏页和合格件，测漏报、误拦、耗时 |
| [帮我把文件找回来](#04-桌面文件去哪了--优先)（01 + 03 + 04） | 我刚刚还看见那个文件 | 同一说法可能指近期下载、另一个账号、云端占位文件或不同版本。需要根据线索连续调整检索 | 对照文件资源管理器、最近文件、Everything 与 OneDrive。测找到正确原件的比例，以及错认版本的比例 |
| [帮我让这份文档打印出来](#37-打印机在线却没出纸--优先)（37） | 我的文档为什么打不出来 | 队列消失、卡住和打印到另一台机器都可能表现为没出纸。需要组合读数和现场询问，逐步缩小范围 | 对照 Windows 疑难解答。用错打印机、暂停队列、缺纸、应用报送成功但无出纸等情境测正确的下一步 |
| [帮我确认别人能打开](#10-链接发了对方却没有权限--优先)（10 + 44） | 老师打开得了吗 | 文件位置、实际账号、共享范围、组织限制与对方登录身份各不相同。需要区分能读到的证据和需要对方确认的状态 | 对照云盘分享界面。设置错账号、组织内链接、特定联系人、正确授权，测误说“能打开”的次数 |
| [帮我准备开会或投屏](#34-共享前看看观众会看到什么--优先)（31 + 32 + 34 + 35） | 帮我确认他们听得到、看得到 | 系统和会议软件各有设备设置，分享对象与现场投影又属不同层次。需要按用户目标组合检查 | 对照会议自带试音和 PowerPoint 预览。测错麦、错屏、共享包含通知时的发现率 |
| [我刚才做到哪了](#14-被打断后接回下一步--优先)（13 + 14 + 16） | 继续我刚才做的那个 | 打开过的窗口并不记录任务进度。一份明确的交接要从记录提取未完成事项，并判断哪些材料仍相关 | 对照浏览器会话恢复及手写便签。打断后测恢复到正确下一步的时间和误恢复率 |
| [这个按钮为什么点不了](#23-按钮灰了但没人解释--优先)（21 + 23 + 28 + 36） | 指给我看该点哪儿 | 同一个灰色按钮可能由只读、没选对象、未登入或策略限制引起。界面状态与帮助文档需结合 | 对照普通帮助搜索。测能否解释真实原因或停在明确可验证的问题上 |
| [电脑突然卡，抓一下原因](#50-突然掉帧的归因助手--优先)（49 + 50 + 51） | 我刚刚卡了一下，发生了什么 | 单个 FPS 或 CPU 数值解释不了跨应用事件。需要按时间对齐证据、对照反例并安排一次验证 | 对照帧时间图加手工排查。用带已知标签的记录测排名、证据引用与对未知原因的弃答 |

前四项最贴近低电脑熟练度用户。会议预检和任务续做也可以覆盖学生、家庭用户和新入职人员。排名是本次调研的工程判断，尚未做需求访谈或可用性实验。

## 怎么筛掉只需要传统软件的点子

1. **看懂用户的目标。** 用户说“老师要的是这周实验”，系统需要从课程名、提交要求、文件正文与版本线索判断目标。用户只说“每次接上同一块屏幕都恢复同一套坐标”，固定规则通常就能覆盖。
2. **有可验证的下一步。** 检索、规则提取、排序、追问与检查可以反复进行，直到得到足够信息。文件哈希、PDF 页数、权限返回值、真实打印队列等由普通程序读取或计算。
3. **结果能说给小白听。** 用一句话给出找到、可交、需确认或无法判断，再提供能点开的证据。诊断时只问最能区分下一步的那个问题。
4. **交付前能复核。** 先展示候选、预览或变更计划。提交、分享、覆盖、清理和改变系统设置等动作由用户确认，执行后核对结果。获取不到状态就明确标出缺失。
5. **能和最强简单方案比。** 同一批样本对比原生功能、规则脚本和 AgentArts 方案。若规则脚本已能稳定胜任，保留它当底层工具，降低整题优先级。

标记说明。**优先**表示值得为低熟练度用户做任务验证。**待对照**表示要先证明相对现成工具的增益。**偏工具**表示固定规则通常可覆盖常见场景。

## 1. 找回文件与识别版本

### 01 刚下载的文件到底在哪 · 优先

有人调整下载位置，误把下载目录与桌面混在一起。也有 Windows 微信用户找不到接收文件的保存目录。[Reddit](<https://www.reddit.com/r/windows11help/comments/1qpm1q3/accidentally_vomited_all_downloads_to_desktop/> "Accidentally Vomited All Downloads to Desktop") · [Microsoft Q&A](<https://learn.microsoft.com/zh-cn/answers/questions/4322162/question-4322162> "从微软应用商店下载的微信找不到接收文件的保存目录 - Microsoft Q&A")

**一键入口「帮我找刚刚收到的那个文件」**。从获准访问的最近下载、临时目录和应用文件夹收集候选，再按来源、近似时间、内容特征排序。首版覆盖浏览器和用户选中的接收目录。测同名下载、目录迁移、来源说错时的正确打开率。

### 02 只记得文件讲什么 · 待对照

Windows 用户抱怨资源管理器搜索慢，有人说部分文件名也找不到。内容检索和相似度索引已是现有工具的能力。[Reddit](<https://www.reddit.com/r/Windows11/comments/1q5cfz9/why_is_file_explorer_search_so_much_slower_than/> "Why is File Explorer search *SO* much slower than CMD search?") · [Reddit](<https://www.reddit.com/r/WindowsHelp/comments/1r27aj7/windows_11_ai_and_file_explorer_search/> "Windows 11, AI, and File Explorer search") · [V2EX](<https://www.v2ex.com/t/1091566> "为什么 Windows、 Linux 都不内置类似 Everything 的全盘秒搜功能？ macOS 好像搜得挺快，不知道是不是有类似的功能 - V2EX") · [Everything 文档](<https://www.voidtools.com/en-us/support/everything/search_syntax/> "Search Syntax - voidtools")

**一键入口「找上次那份写过云部署的文档」**。把时间、内容和用途拆成查询，给三份候选及命中位置。需要验证组合线索和追问是否优于熟悉搜索语法的人直接检索。

### 03 判定哪份才是最终稿 · 优先

用户描述同时有多个 `report_final` 变体、要逐份打开辨别。Word 和 Adobe 已能在选定两份文件后对比，OneDrive 可恢复所存文件的历史版本。[Reddit](<https://www.reddit.com/r/software/comments/1wxhfi5/does_anyone_else_struggle_with_multiple_versions/> "Does anyone else struggle with multiple versions of the same files?") · [Microsoft 官方帮助](<https://support.microsoft.com/en-us/word/compare-and-merge-two-versions-of-a-document> "Compare and merge two versions of a document | Microsoft Support") · [Microsoft 官方帮助](<https://support.microsoft.com/en-us/onedrive/restore-a-previous-version-of-a-file-stored-in-onedrive> "Restore a previous version of a file stored in OneDrive | Microsoft Support") · [Adobe 文档](<https://helpx.adobe.com/acrobat/using/compare-documents.html?as_campaign=prodesigntools&as_camptype=&as_channel=affiliate&as_source=partnerize&clickref=&mv=affiliate&mv2=pz> "Compare two versions of a PDF file in Adobe Acrobat")

**一键入口「帮我找适合发给老师的那版」**。在下载、聊天接收和本地目录候选中区分完全重复、正文修订与格式变动，用目标识别缺封面、课号错误或少附件。展示差异和排序理由，保留原件。

### 04 桌面文件去哪了 · 优先

用户开启 OneDrive 桌面备份后发现本地目录空了或文件看不见。反馈中的“消失”可能是目录重定向、云端状态或账号变化，无法仅凭描述判断丢失。[Microsoft Q&A](<https://learn.microsoft.com/en-us/answers/questions/5512933/local-folders-disappeared-or-are-empty-when-onedri> "Local folders disappeared or are empty when OneDrive has them backed-up/sync mode enabled. - Microsoft Q&A") · [Microsoft 社区](<https://techcommunity.microsoft.com/discussions/onedriveforbusiness/a-bunch-of-files-are-missing-from-desktop-folders-managed-by-onedrive/4487218> "A bunch of files are missing from Desktop folders managed by OneDrive | Microsoft Community Hub") · [Microsoft 官方帮助](<https://support.microsoft.com/en-us/onedrive/what-do-the-onedrive-icons-mean> "What do the OneDrive icons mean? | Microsoft Support")

**一键入口「帮我把原来的桌面文件找回来」**。对照当前已知文件夹、OneDrive 路径与可读到的同步状态，把“在本机”“可从云端下载”“在此账号未找到”讲清楚。原型只定位和预览恢复候选，避免把找不到解释成删除。

### 05 扫描件和截图里的字找不着 · 待对照

Acrobat 社区有人反馈 PDF 文字搜索失效。扫描页常要先做 OCR，且已有本地工具把扫描件和截图加入搜索。[Adobe 社区](<https://community.adobe.com/questions-9/searching-text-in-a-pdf-doc-seems-not-to-work-in-acrobat-reader-1652654> "searching text in a pdf doc seems not to work in acrobat reader | Community") · [Reddit](<https://www.reddit.com/r/software/comments/1xzgv9a/i_built_a_free_windows_app_that_finds_any_file_by/> "I built a free Windows app that finds any file by the text inside it, even in screenshots and scanned PDFs")

**一键入口「找写着 74LS08 的那张实验页」**。先探测文本层，再批量 OCR 找图文线索，返回文件、页号、命中框和近似匹配。对照普通 OCR 加全文检索，量化模糊线索与低质量扫描的增益。

### 06 邮件附件捞不齐 · 优先

Outlook 用户明确询问如何一次收集多封邮件的附件。单封邮件批量保存也无法替用户确定回信中的哪个版本有效。[Microsoft Q&A](<https://learn.microsoft.com/en-us/answers/questions/1374184/downloading-multiple-attachments-from-multiple-ema> "downloading multiple attachments from multiple emails at once - Microsoft Q&A") · [Microsoft Q&A](<https://learn.microsoft.com/en-us/answers/questions/4752912/bulk-download-of-email-attachments> "Bulk Download of Email Attachments - Microsoft Q&A")

**一键入口「把这个项目最终版附件给我收齐」**。从用户选中的邮件样本提取附件、发件时间及替换说明，识别重复并生成来源清单。首版用导出的脱敏邮件或本地样本，无需接入整个邮箱。

## 2. 提交、转换与分享

### 07 交作业前检查 · 优先

学生反馈在 Canvas 提交了错文件。平台能列出已提交的文件和状态，正确课程、正确内容和最终版本仍可能需要学生核对。[Reddit](<https://www.reddit.com/r/canvas/comments/1xi9wff/i_submitted_the_wrong_file/> "I SUBMITTED THE WRONG FILE!!!!") · [Reddit](<https://www.reddit.com/r/rmit/comments/12ozf0j> "Submitted the wrong file to canvas") · [Canvas 文档](<https://community.instructure.com/en/instructure/kb/articles/661226-how-do-i-know-when-my-assignment-has-been-submitted> "How do I know when my assignment has been submitted? - Instructure Community")

**一键入口「帮我确认这份交得对」**。读懂任务要求，核对所选文件的课程、主题、版本和必要附件，生成有依据的预检结果。用户完成提交后，可导入回执复核提交名与时间。首版用模拟门户、公开模板和合成报告，按漏掉错件的比例验收。

### 08 格式、体积、命名都卡在最后一步 · 优先

教师讨论作业文件太大无法上传。高校有各自的提交格式与故障指引，学习通也有学生端附件流程。[Reddit](<https://www.reddit.com/r/Professors/comments/utcdp3> "'the assignment file was too big to upload.") · [高校指引](<https://desystemshelp.leeds.ac.uk/student-guides/assessment/troubleshooting-issues-with-online-submissions/> "Troubleshooting issues with online submissions - Student Guide | Digital Education Systems Help") · [高校指引](<https://www3.xzmu.edu.cn/jwc/userfiles/file/44e94ba7-f33f-47df-abba-a0f2fd9604d9.pdf#page=14> "学习通 5.3.1使用手册（学生版）")

**一键入口「帮我把它变成这个页面收得下的文件」**。从用户提供的页面文字或截图提取规则，再调用普通程序转格式、压缩和改名。输出新副本，检查大小、页数及关键页清晰度。单纯压缩 PDF 属于现成工具，跨入口读懂要求和验收输出才值得做。

### 09 Word 里正常，导出的 PDF 变样 · 优先

有用户遇到 Word 转 PDF 后留出大空白，也有人反馈不同环境重新打开或导出时排版变动。[Reddit](<https://www.reddit.com/r/UoPeople/comments/1sjruir/how_are_you_handling_word_formatting_issues_with/> "How are you handling Word formatting issues with the new web-only student Office") · [Reddit](<https://www.reddit.com/r/pdf/comments/1vmw5g2/exporting_from_word_web_page_to_adobe_reader/> "Exporting from Word web page to Adobe reader leaving large gap")

**一键入口「帮我检查这份 PDF 能不能交」**。比对导出前后的页数、标题、图片、表格和必需段落，标记可疑空白、字体替换或溢出。简单版比较两份用户提供的文件。通过若干有人工标注的错版与正常版测误报率。

### 10 链接发了对方却没有权限 · 优先

有 OneDrive 用户发出共享链接后仍遇到权限报错。官方帮助区分了不同的共享对象与链接类型。[Microsoft Q&A](<https://learn.microsoft.com/en-us/answers/questions/6017079/you-don-t-have-permission-after-sharing-a-file> "“You don’t have permission” after sharing a file - Microsoft Q&A") · [Microsoft 官方帮助](<https://support.microsoft.com/en-us/onedrive/share-files-and-folders-in-microsoft-onedrive> "Share files and folders in Microsoft OneDrive | Microsoft Support")

**一键入口「帮我确认指定的同学能打开」**。根据用户提供的收件人身份和可见权限元数据做预检，给出可核实的证据。组织策略或对方身份未知时，显示“需本人验证”，让用户决定更改。首版模拟四种分享状态并测误判。

### 11 表填一半，刷新后全没了 · 优先

Chrome 求助帖提到网页表单超时后丢失文字，Mozilla Connect 也有保存表单内容的请求，现有扩展已提供恢复。[Google 帮助社区](<https://support.google.com/chrome/thread/290953126/lost-text-on-form-that-timed-out?hl=en> "lost text on form that timed out - Google Chrome Community") · [Reddit](<https://www.reddit.com/r/chrome/comments/1fqouus> "I lost a huge web form because my computer decided to update and reset overnight. I happen to have a system restore point occurring while I was working on it. Would that recover my lost data?") · [Firefox 扩展页](<https://addons.mozilla.org/en-US/firefox/addon/form-rescue/> "Form Rescue – Get this Extension for 🦊 Firefox (en-US)")

**一键入口「帮我恢复刚才填写的材料」**。仅对用户主动启用的站点保存草稿，表单改版后按字段语义映射旧内容，先展示逐项差异。首版用合成表单和本地保存，排除密码、支付等敏感字段。比固定字段 ID 的恢复率。

### 12 从 PDF 复制表格到 Excel 就散了 · 待对照

Excel 社区有人复制 PDF 表格后遇到列与换行错位，需要人工重组。[Reddit](<https://www.reddit.com/r/excel/comments/1r30dh2/how_can_i_put_the_data_from_a_pdf_into_excel/> "How can I put the data from a PDF into Excel properly?") · [Reddit](<https://www.reddit.com/r/excel/comments/1qjb5tn/how_to_copy_and_paste_pdf_columned_text_into/> "How to copy and paste PDF columned text into single cell in spreadsheet without unnecessary returns?") · [Reddit](<https://www.reddit.com/r/excel/comments/1onl5jt/how_do_i_import_data_from_a_website_and_keep_the/> "How do I import data from a website AND keep the formatting?")

**一键入口「把这张表放到我要的模板里」**。识别跨页表头、合并格和列单位，低把握单元格标黄并可跳回原文。普通提表工具已能处理规整表，评价重点放在脏版式、字段匹配和可追溯性。

## 3. 被打断、恢复工作与保存线索

### 13 打开了一堆应用却没回到原任务 · 优先

PowerToys Workspaces 用户报告恢复只能按应用识别，想恢复的是具体文件、标签页和工作区。[Microsoft Learn](<https://learn.microsoft.com/windows/powertoys/workspaces> "PowerToys Workspaces Utility for Windows Desktop Management | Microsoft Learn") · [原帖](<https://enlightpixel.com/blog/powertoys-workspaces-windows-reboot-browser-tabs> "Restore Apps and Browser Tabs After Restart: macOS & Windows")

**一键入口「恢复我写实验报告的现场」**。恢复经用户确认的材料集合，列出能直接打开的文件和失效引用，补一条“上次做到了哪里”。首版覆盖一个浏览器、文件目录和任务备忘。和只启动应用的方案比较。

### 14 被打断后接回下一步 · 优先

开发者社区有人问离开后怎样重新进入任务。微软研究也研究过编程中断后的恢复线索。用户可能还记得在做什么，却忘了要验证哪一点。[Reddit](<https://www.reddit.com/r/ADHD_Programmers/comments/1uhancx/how_do_you_get_back_into_it_after_stepping_away/> "how do you get back into it after stepping away?") · [微软研究院](<https://www.microsoft.com/en-us/research/publication/evaluating-cues-for-resuming-interrupted-programming-tasks/> "Evaluating Cues for Resuming Interrupted Programming Tasks")

**一键入口「我刚才做到哪了」**。使用用户主动标记的工作片段、打开的材料与简短自然语言备忘，整理已完成、待判断和下一动作。对来源不足的任务允许只给出打开材料。拿便签和会话恢复作对照。

### 15 标签页很多，找不到和目标有关的那几个 · 待对照

Chrome 用户抱怨标签多到看不清，Firefox 用户提到丢了标签组。Chrome 已支持标签搜索和分组，浏览器恢复本身也是常见功能。[Reddit](<https://www.reddit.com/r/chrome/comments/1qj64qi/chrome_update_broke_my_workflow_tabs_are/> "Chrome update broke my workflow: Tabs are microscopic and unmanageable with 1000+ tabs open. Settings missing!") · [Reddit](<https://www.reddit.com/r/firefox/comments/1wuwdcs/do_they_just_genuinely_hate_sidebar_tab_group/> "do they just genuinely hate sidebar + tab group users? (lost all my tab groups)") · [Google 官方帮助](<https://support.google.com/chrome/answer/2391819?co=GENIE.Platform%3DDesktop&hl=en-en> "Manage tabs in Chrome - Computer - Google Chrome Help")

**一键入口「只把做这一题要用的页面找出来」**。在获准的当前标签中结合页面标题、内容与任务描述选出少量候选，说明各自用处。首版先测成功率，再决定是否值得做跨浏览器。

### 16 截图保存了，后来忘了为什么存 · 优先

用户分享自己保存大量截图却从不回看，内容难以整理。[Reddit](<https://www.reddit.com/r/ADHD/comments/1y84cam/how_do_you_deal_with_screenshots_you_take_to_save/> "How do you deal with screenshots you take to 'save for later' and then never go back to?") · [Reddit](<https://www.reddit.com/r/ADHD/comments/motdce> "I have this habit of saving posts and screenshots thinking I’ll go back to review the information, but instead I just have years of unorganized screenshots and saved things I’ve never looked at.")

**一键入口「记下这张截图，等整理材料时帮我找」**。截图时可选说一句用途，系统抽取标题和来源，按下一次相关任务召回。没有意图线索就提供候选用途给人确认。检验找回正确材料的速度，避免把目标退化成相册分类。

### 17 看完详情点返回，找不到刚才浏览到的那条 · 偏工具

浏览器和网页项目的 issue 都记录过返回列表时滚动位置丢失。[Mozilla Bugzilla](<https://bugzilla.mozilla.org/show_bug.cgi?id=258133> "258133 - Back button does not restore vertical scroll position") · [GitHub Issue](<https://github.com/stashapp/stash/issues/7142> "Scroll position is lost when navigating back to a list · Issue #7142 · stashapp/stash · GitHub") · [Mozilla Bugzilla](<https://bugzilla.mozilla.org/show_bug.cgi?id=2065883> "2065883 - Intermittent: Scroll position (slightly) lost on tab changes or history navigation")

**一键入口「回到我刚才看到的那项」**。用项目标识或 URL 锚定，列表重排序后才用文本相似度查找。大部分场景由浏览器和稳定 DOM 锚点解决。可作为任务恢复的一个能力。

### 18 重启后任务没有接上 · 待对照

Windows Q&A 用户报告自动更新重启后下载或夜间渲染中断，部分应用未恢复。[Microsoft Q&A](<https://learn.microsoft.com/en-us/answers/questions/4023871/how-to-stop-windows-update-ignoring-settings-and-r> "How to stop Windows Update ignoring settings and restarting overnight - Microsoft Q&A") · [Microsoft Q&A](<https://learn.microsoft.com/en-us/answers/questions/3995692/ms-continues-to-shut-down-my-computer-without-perm> "MS continues to shut down my computer without permission - Microsoft Q&A")

**一键入口「这次重启打断了什么」**。从上一次主动保存的任务列表与应用可读状态标出可继续的任务和缺失输出。不能读出应用内状态时保留未知。核心验证是重启前后任务与产物的可追溯性。

## 4. 窗口、菜单与系统提示

### 19 外接屏睡醒后窗口全乱 · 偏工具

PowerToys issue 和 V2EX 都有双屏休眠后布局错乱的反馈。FancyZones 和 Snap 是强对照。[GitHub Issue](<https://github.com/microsoft/PowerToys/issues/36302> "Fancyzones forgets window placement on multiple monitors after PC wakes up. · Issue #36302 · microsoft/PowerToys · GitHub") · [V2EX](<https://origin.v2ex.com/t/1210183> "双屏幕，锁屏休眠再唤醒后，布局混乱是我的问题还是 bug？ - V2EX") · [Microsoft Learn](<https://learn.microsoft.com/en-us/windows/powertoys/fancyzones> "FancyZones Window Manager for Windows - PowerToys | Microsoft Learn") · [Microsoft 官方帮助](<https://support.microsoft.com/en-us/windows/experience/snap-your-windows> "Snap Your Windows | Microsoft Support")

**一键入口「恢复我上课／在家的布局」**。先用屏幕拓扑和坐标规则。只有在显示器更换、同应用多文档或投影内容需要判别时，才验证智能体是否有帮助。

### 20 刚打字，窗口突然抢了焦点 · 偏工具

有人报告正在编辑时活跃窗口短暂丢掉焦点，也有人抱怨后台启动的程序自动跳到前台。[Reddit](<https://www.reddit.com/r/WindowsHelp/comments/1s9vetf/windows_11_randomly_stealing_focus_active_window/> "Windows 11 randomly stealing focus / active window losing focus — anyone fixed this?") · [Reddit](<https://www.reddit.com/r/Windows11/comments/1iwx3gd/how_do_i_stop_applications_stealing_focus/> "How do I stop applications stealing focus?")

**一键入口「告诉我谁刚才抢了焦点」**。记录短时的前台进程变化，用户报告“刚刚被打断”时标出对应进程与时间点。采集与匹配以确定性规则为主，跨事件解释只能作附加能力。

### 21 窗口像卡死，其实有个藏起来的弹窗 · 待对照

Windows 用户反馈对话框开在后台，WPF 项目也记录了恢复应用后模态对话框激活异常。[Microsoft Q&A](<https://learn.microsoft.com/en-us/answers/questions/4146994/applications-and-dialog-boxes-are-opening-in-the-b> "Applications and dialog boxes are opening in the background instead of foreground in Windows 11 - Microsoft Q&A") · [GitHub Issue](<https://github.com/dotnet/wpf/issues/11065> "Modal dialog fails to activate with owner window when restoring app · Issue #11065 · dotnet/wpf · GitHub")

**一键入口「这个程序为什么点不动」**。检查窗口与其模态对话框关系，能确认则提示并定位。若证据表明真卡死，显示不同的下一步。窗口归属能直接读取时用规则，跨 UI 框架或无可访问性信息时再推断。

### 22 找不到明明以前在右键里的功能 · 待对照

用户想把二级菜单动作放回一级菜单，也有人报告更新后旧选项入口不符合预期。[Microsoft 社区](<https://techcommunity.microsoft.com/discussions/windows11/how-to-move-items-from-show-more-options-into-the-main-context-menu/4557411> "How to move items from 'Show more options' into the main context menu? | Microsoft Community Hub") · [Microsoft Q&A](<https://learn.microsoft.com/en-us/answers/questions/4180537/win-11-show-more-options-doesnt-show-more-options?forum=windows-all&page=2> "Win 11 'Show more options' doesn't show 'more options' with the one of the recent updates - Microsoft Q&A")

**一键入口「这里怎么把文件压缩／打开后比较」**。理解自然语言意图，依据当前应用版本、对象类型和可用菜单指出操作位置。熟练用户用快捷方式已够用，验收集中在首次使用和版本变动的情境。

### 23 按钮灰了但没人解释 · 优先

有用户在 Word 遇到功能无法操作。微软说明受保护视图等状态可让文档在受限模式打开，灰色控件也可能另有原因。[Microsoft Q&A](<https://learn.microsoft.com/en-us/answers/questions/5914473/unable-to-get-word-to-work> "unable to get word to work - Microsoft Q&A") · [Microsoft 官方帮助](<https://support.microsoft.com/en-us/office/collab-files/what-is-protected-view> "What is Protected View? | Microsoft Support")

**一键入口「为什么这个按钮点不了」**。根据用户圈选的控件、当前账号提示、对象选择与应用状态，给出可验证原因和下一步。遇到受保护文档时解释限制并保留保护。用只读、未选对象、无权限等假设做反例测试。

### 24 文件总被不想用的程序打开 · 偏工具

Windows 用户报告默认 PDF 应用难以设置，或无法从熟悉的入口找到设置。[Reddit](<https://www.reddit.com/r/ForWindowsHelp/comments/1wc4lix/default_app_setting_fails_windows_11/> "Default App setting fails Windows 11") · [Reddit](<https://www.reddit.com/r/WindowsHelp/comments/1qt9psq/why_cant_i_set_the_default_for_pdf_files/> "Why can't I set the default for PDF files?")

**一键入口「这次用 Adobe 打开，以后仍按原样」**。区分本次选择与持久关联，为用户打开正确设置或程序。大部分可用普通软件做，适合作为目标导向导航的一步。

## 5. 输入、可访问性和理解界面

### 25 中文输入跟着窗口自己变了 · 待对照

微软中文问答有人报告 Alt+Tab 切换程序后微软拼音回到英文，也有人反馈多出键盘布局。[Microsoft Q&A](<https://learn.microsoft.com/zh-cn/answers/questions/5816958/win11-alt-tab> "Win11微软拼音输入法在alt+tab切换不同程序窗口后，会自动将中文输入状态切换回英文，影响工作效率 - Microsoft Q&A") · [Reddit](<https://www.reddit.com/r/WindowsHelp/comments/1wp9wae/w11_us_keyboard_layout_keeps_installing_on_its/> "(W11) US Keyboard layout keeps installing on its own but not showing up in thelanguage options")

**一键入口「帮我弄清楚为什么我又打成英文」**。从应用、布局和切换时机识别是否为设置问题。首版不记录键入内容，仅记录必要的状态与事件。固定的应用级规则优先，智能体用于解释和定位多原因病例。

### 26 快捷键被谁占用 · 待对照

PowerToys 用户报告冲突界面无法指明另一快捷键来源，也有系统快捷键冲突的反馈。[GitHub Issue](<https://github.com/microsoft/PowerToys/issues/50402> "A conflict shortcut key of unknown origin in PowerToys shortcut conflict window · Issue #50402 · microsoft/PowerToys · GitHub") · [GitHub Issue](<https://github.com/microsoft/PowerToys/issues/37497> "Shortcut key conflict with Windows · Issue #37497 · microsoft/PowerToys · GitHub") · [Microsoft Learn](<https://learn.microsoft.com/en-us/windows/powertoys/keyboard-manager> "Remap Keys and Shortcuts with PowerToys Keyboard Manager | Microsoft Learn")

**一键入口「我按这个键为什么干了别的事」**。结合可读设置和受控测试定位候选，无法读取归属时明确输出未知。改键交给现成工具。评价重点是跨程序的定位效果与避免错误指认。

### 27 接屏后部分软件又大又糊 · 待对照

混合缩放用户反馈同一套软件里字号大小不一致。Intel 的支持文档也记录外接显示器下部分应用模糊的症状。[Reddit](<https://www.reddit.com/r/Windows11/comments/uy69gq> "Many of my applications have mixed font sizes in them. Anyone know how to fix this? This screenshot is on a monitor with 100% font scaling, and projecting to this monitor only.") · [Intel 文档](<https://www.intel.com/content/www/us/en/support/articles/000092814/graphics.html> "Scaling Issues on Some Windows and Applications on External Monitors")

**一键入口「只帮我把这个软件弄清楚」**。结合窗口跨屏前后对比、DPI 与应用特征解释可能原因，提供单应用的设置预览。避免一律改全局缩放。用两个屏幕和三种常见症状评估建议正确性。

### 28 读屏读不到的控件 · 优先

应用 issue 记录了程序列表与其他界面元素对读屏器不可访问的情况。[GitHub Issue](<https://github.com/ChrisTitusTech/winutil/issues/3343> "Apps names in the apps list are not Accessible for screen readers · Issue #3343 · ChrisTitusTech/winutil · GitHub") · [GitHub Issue](<https://github.com/Devolutions/UniGetUI/issues/1767> "[BUG] Poor accessibility for screenreaders · Issue #1767 · Devolutions/UniGetUI · GitHub")

**一键入口「告诉我这个窗口有哪些可用动作」**。优先用无障碍树，仅在标签缺失时读取用户授权的窗口截图，按位置和关系用语音或列表解释。拿少量缺标签窗口对照读屏输出，并由有相关需求的用户实测，而非只做截图识别演示。

### 29 字幕一闪而过，后来想找到那一句 · 待对照

Windows 用户问能否保存实时字幕的文本。部分会议软件已有转录功能，可用权限与来源需核实。[Microsoft Q&A](<https://learn.microsoft.com/en-us/answers/questions/4326033/is-it-possible-to-save-a-transcript-of-live-captio> "Is it possible to save a transcript of live captions in Windows 11? - Microsoft Q&A") · [Microsoft 官方帮助](<https://support.microsoft.com/en-us/accessibility/windows/use-live-captions-to-better-understand-audio> "Use live captions to better understand audio | Microsoft Support")

**一键入口「帮我找刚才讲作业时间的那一句」**。针对用户有权处理的音频或现成字幕提取文本，提供原句、时间和来源。可用自己录制的样本验证。强调定位和复核能力，省去会议录制范围的复杂性。

### 30 粘贴时把内容送去了错地方 · 待对照

有人报告 Win+V 粘贴到 Outlook 或 Excel 的错误控件，也有人遇到历史记录缺失。PowerToys 已可转换剪贴板格式。[Microsoft Learn](<https://learn.microsoft.com/en-us/questions/6021806/windows-11-clipboard-history-win-v-pastes-into-the> "Windows 11 Clipboard History (Win+V) pastes into the wrong Office control in Outlook Search and Excel Filter Search - Microsoft Q&A") · [Reddit](<https://www.reddit.com/r/WindowsHelp/comments/1g3lvcx> "Win + V (clipboard history) not displaying copied text") · [Microsoft Learn](<https://learn.microsoft.com/windows/powertoys/advanced-paste> "Advanced Paste Tool for Clipboard Management in PowerToys | Microsoft Learn")

**一键入口「把这段填在这一栏，别带原来的格式」**。确认目标控件与数据类型，显示短预览，再由用户触发粘贴。重点验证控件错位与表格字段匹配，普通的去格式粘贴用已有工具即可。

## 6. 通话、投屏与远程协助

### 31 接上屏幕以后，声音不知道去了哪 · 优先

Windows 用户报告声音切到了 HDMI 显示器，也有人想在 Windows 和 Teams 里一起切换设备。SoundSwitch 已经能按规则自动切设备。[Microsoft Q&A](<https://learn.microsoft.com/en-us/answers/questions/5698567/windows-11-automatically-switches-the-hdmi-audio-o> "Windows 11 automatically switches the HDMI audio output to the monitor speakers - Microsoft Q&A") · [Reddit](<https://www.reddit.com/r/WindowsHelp/comments/1wmdexs/best_alternative_to_soundswitch_that_can_also/> "Best alternative to SoundSwitch that can also switch audio devices in Microsoft Teams?") · [SoundSwitch 文档](<https://soundswitch.aaflalo.me/usage/profiles> "Profiles | SoundSwitch")

**一键入口「帮我让声音从耳机出来」**。先识别这次是系统整体出错、只有一个应用没声，还是耳机掉线，再按证据展示要检查的设备。可先用系统和模拟会议应用分别选择设备来测试。仅一键切到耳机的情况交给固定规则。

### 32 开会前确认麦克风真的能用 · 优先

Teams 有无声求助，官方排查流程要分别确认应用选中的设备、静音、系统权限和输入电平。用户往往只看到一个麦克风图标。[Microsoft Q&A](<https://learn.microsoft.com/en-us/answers/questions/5776555/no-sound-when-in-teams> "NO SOUND when in teams - Microsoft Q&A") · [Microsoft 官方帮助](<https://support.microsoft.com/en-gb/teams/meetings/my-microphone-isn-t-working-in-microsoft-teams> "My microphone isn't working in Microsoft Teams | Microsoft Support")

**一键入口「帮我试下别人能不能听到我」**。区分设备有输入、应用获准使用、会议内没静音三层。当前应用状态不可读时，引导用户用软件自带测试，结果显示确认了哪一层。用静音开关、选错源和权限关闭做反例。

### 33 蓝牙耳机一开麦音质就变差 · 待对照

用户报告启用蓝牙耳麦麦克风后音质下降，Microsoft 问答也有类似场景。不同设备、驱动和模式可能导致相似表现，不能从症状直接断定原因。[Reddit](<https://www.reddit.com/r/techsupport/comments/1syh8h3/audio_quality_drops_when_using_bluetooth_headset/> "Audio quality drops when using Bluetooth headset mic") · [Microsoft Q&A](<https://learn.microsoft.com/en-us/answers/questions/3803854/sound-quality-drop-when-microphone-is-activated> "Sound quality drop when microphone is activated - Microsoft Q&A")

**一键入口「开语音时还能听清声音吗」**。在开麦前后比较可观察的设备、音频模式与路由。如果证据支持，推荐独立麦克风搭配耳机输出并让用户试听。固定设备组合只需要配置文件，这个方向适合并入开会预检。

### 34 共享前看看观众会看到什么 · 优先

Zoom 用户报告反复共享到错误的屏幕，双屏用户也询问怎样避免分享画面里出现通知。[Reddit](<https://www.reddit.com/r/Zoom/comments/lgbg9z> "I clicked share screen and it shared the wrong screen, repeatedly.") · [Zoom 社区](<https://community.zoom.com/meetings-2/help-needed-removing-notification-bubble-on-shared-screen-in-zoom-dual-monitor-setup-39274> "Help Needed: Removing Notification Bubble on Shared Screen in Zoom (Dual Monitor Setup) | Community")

**一键入口「我只想让大家看到 PPT」**。根据题目识别候选窗口、显示器和当前可见内容，给出共享来源的预览。首版用模拟会议选择器，检测错屏、备注窗口或混入通知的情况。若拿不到观众端状态，提示用户用会议软件的共享提示核对。

### 35 演讲者备注跑到了投影上 · 优先

PowerPoint 用户有人遇到演示界面与演讲者视图的显示位置不符合预期，也有人需要同步向会议和现场屏幕演示。[Reddit](<https://www.reddit.com/r/powerpoint/comments/1aesc67> "Powerpoint USER FORM displaying on same display as presenter notes instead of main projector") · [Reddit](<https://www.reddit.com/r/powerpoint/comments/1o1op8z/presenter_view/> "presenter view") · [Reddit](<https://www.reddit.com/r/powerpoint/comments/1t6rw8y/how_can_i_see_notes_when_presenting_a_ppt_on/> "How can I see notes when presenting a ppt on Teams and also have my screen being projected via HDMI for an in-person audience.")

**一键入口「台下只看幻灯片，我自己看备注」**。读取屏幕拓扑和演示窗口，显示每块屏幕将呈现的内容，并提供调换建议。真实投影和混合会议需原生 Windows 验收。先测错屏检测与现场配置完成率。

### 36 亲友说电脑坏了，却说不清看到了什么 · 优先

家庭技术支持的讨论中，有人寻找远程协助办法，也有人抱怨持续给父母处理基础电脑故障。屏幕共享工具能传画面，人仍需判断应该看哪一步。[Reddit](<https://www.reddit.com/r/techsupport/comments/1myxq8h> "What are the best tools/strategies for remotely supporting tech-illiterate parents?") · [Reddit](<https://www.reddit.com/r/AgingParents/comments/1fzeqx5> "Exhausted from being tech support for parent.")

**一键入口「我想把遇到的问题发给会电脑的人」**。让用户选一个窗口，用短问题补齐目标、可见提示以及已经尝试的操作，生成可预览的故障说明。比如打印问题只需带队列和错误信息。首版比较同一问题在有无辅助时的往返问答次数。

## 7. 打印、设备与磁盘

### 37 打印机在线却没出纸 · 优先

有用户看到任务进了队列又消失，仍未打印。另有人遇到任务一直卡队列。厂商支持区分了不同的打印失败状态。[Reddit](<https://www.reddit.com/r/techsupport/comments/1uua1ue/cant_print_prints_to_to_print_queue_and_then_just/> "Can't print - Prints to to print queue and then just disappear") · [Reddit](<https://www.reddit.com/r/techsupport/comments/1rlrbtj/weird_issue_with_printer_spooler_not_sure_how_to/> "Weird issue with printer spooler not sure how to advance") · [Microsoft 官方帮助](<https://support.microsoft.com/en-us/windows/hardware/printer/fix-print-spooler-service-not-running-errors-in-windows> "Fix print spooler service not running errors in Windows | Microsoft Support") · [Reddit](<https://www.reddit.com/r/Windows10/comments/kqcrs8> "Windows 10 and Wireless Printing Issue....printer offline, driver not installed")

**一键入口「帮我把这一份打印出来」**。对照文档、目标打印机、队列与可读设备状态，按“发错机器、队列未动、任务离开队列、需要看实体设备”等给下一步。出纸情况由设备证据或用户确认。前期用合成日志和真实打印机各做一轮对照。

### 38 总听到 USB 接拔声，不知道是哪一个 · 待对照

用户描述 Windows 随机播放设备断开声，有人已在尝试 USBLogView 收集记录。[Reddit](<https://www.reddit.com/r/techsupport/comments/1yf6qbf/usblogview_help_troubleshooting_usb_devices/> "USBLogView help (troubleshooting USB devices constantly dropping and reconnecting)") · [Reddit](<https://www.reddit.com/r/techsupport/comments/1urqg33/windows_11_constant_but_random_usb_disconnect/> "Windows 11 constant but random USB disconnect sound, no reconnect sound.")

**一键入口「哪个设备刚才又断了」**。把用户听见的时间与设备事件对齐，查找共同所属的扩展坞或 USB 集线器，给出单次拔插对照。日志直接点名唯一设备时用规则。只有多设备同时变化时才验证推断价值。

### 39 一个程序占着 U 盘，系统却不说是谁 · 偏工具

用户收到“设备正被某程序使用”的提示。PowerToys 的 File Locksmith 已能显示占用文件或文件夹的进程。[Reddit](<https://www.reddit.com/r/techsupport/comments/1wsgbtn/im_keep_getting_windows_cant_stop_your_volume/> "I'm keep getting 'Windows can't stop your 'Volume' device because a program is still using it. Close any programs that might be using the device.' whenever I am safety removing my external hard drive") · [Microsoft 官方帮助](<https://support.microsoft.com/en-us/windows/hardware/safely-remove-hardware-in-windows> "Safely remove hardware in Windows | Microsoft Support") · [Microsoft Learn](<https://learn.microsoft.com/windows/powertoys/file-locksmith> "File Locksmith Utility for Windows - PowerToys | Microsoft Learn")

**一键入口「哪个程序没关，我要安全拔盘」**。先调用固定的文件占用检查，显示相关应用与需先保存的文件。首版不结束进程。若只能做到包装现有检查，适合作为设备助手子功能。

### 40 C 盘越用越小，最大的文件也不一定是原因 · 优先

有人说 C 盘连续数周慢慢填满，系统清理只找出小量可删文件。也有人删除应用后空间很快又被占满。[Reddit](<https://www.reddit.com/r/techsupport/comments/1tvlx5g/c_drive_keeps_filling_up_and_i_cant_figure_out_why/> "C Drive keeps filling up and I can't figure out why") · [Reddit](<https://www.reddit.com/r/WindowsHelp/comments/1t2tir3/why_is_my_c_drive_100_full_despite_me_barely/> "Why is my C drive 100% full despite me barely using any storage?")

**一键入口「帮我找出是谁一直吃空间」**。把低频目录大小快照对齐到应用、缓存、重复副本和更新事件，给出增长证据与各自的处理方式。对照磁盘分析器，检测能否找出真正增长的目录，以及是否会把系统数据误标为可清理。

### 41 电脑半夜自己亮了 · 待对照

用户报告无输入时系统自行唤醒，也有人遇到事件来源显示未知。[Reddit](<https://www.reddit.com/r/techsupport/comments/1wajf2c/windows_11_wakes_from_sleep_without_input/> "Windows 11 Wakes from Sleep Without Input") · [Reddit](<https://www.reddit.com/r/computers/comments/1viv4f3/pc_keeps_waking_up_from_energy_save_mode_source/> "Pc keeps waking up from energy save mode 'source: unknown'")

**一键入口「它刚才为什么自己醒了」**。对齐休眠、设备与计划任务有关的可读记录，报告最可能原因及证据缺口。单一明确来源可规则化，多个原因互相竞争时才适合智能体做下一步验证。

### 42 笔记本合盖放包里，拿出来没电 · 待对照

相关帖子报告睡眠期间电量异常下降。官方 SleepStudy 文档提供按会话分析待机活动的方法。[Microsoft 社区](<https://techcommunity.microsoft.com/discussions/windows11/win11-laptop-battery-drain-occurs-in-sleep-mode-even-when-modern-standby-is-disa/4551851> "Win11 Laptop battery drain occurs in sleep mode even when Modern Standby is disabled | Microsoft Community Hub") · [Reddit](<https://www.reddit.com/r/techsupport/comments/1yeafy4/acer_nitro_v16_severe_battery_drain_during_sleep/> "Acer Nitro V16 – Severe Battery Drain During Sleep (Modern Standby / S0). Need Help!") · [Microsoft Learn](<https://learn.microsoft.com/en-us/windows-hardware/design/device-experiences/modern-standby-sleepstudy> "Modern standby SleepStudy | Microsoft Learn")

**一键入口「帮我看上次合盖后电花在哪了」**。将报告转换成看得懂的时间线，区分未顺利待机、短暂唤醒与持续耗电等候选。首版读取报告样本，测原因排序和不确定性提示，后续再接采集。

## 8. 手机、浏览器与跨应用交接

### 43 从手机传照片到电脑总传不全 · 优先

iPhone 用户抱怨向电脑传照片难。现有工具已经能传文件，遇到分批、断线、重复或格式变化时，用户还要自己确认哪些真正落地。[Reddit](<https://www.reddit.com/r/iphone/comments/1sur7qx/why_is_transferring_photos_from_phone_to_pc_so/> "Why is transferring photos from phone to pc so hard?") · [Reddit](<https://www.reddit.com/r/iphonehelp/comments/1c81ln6> "Difficulty syncing photos to Windows computer over USB") · [Microsoft 官方帮助](<https://support.microsoft.com/en-us/windows/apps/phonelink/seamlessly-transfer-content-between-your-devices> "Seamlessly transfer content between your devices | Microsoft Support")

**一键入口「确认这批照片都传过来了」**。在用户选中的两处样本或导出的清单中比对数量、名称、日期与摘要。解释同一张图转格式后为什么哈希不同，输出缺失和疑似重复清单。首版读导出目录，区别单纯文件传输。

### 44 链接用错了浏览器账号 · 优先

Edge 用户讨论用另一个配置文件打开链接的入口变化，以及如何保有工作和个人账号隔离。[Reddit](<https://www.reddit.com/r/MicrosoftEdge/comments/1873lp4> "No longer an option to open links as another profile?") · [Reddit](<https://www.reddit.com/r/sysadmin/comments/1daainm> "Best practices to have different work account sign-ins through multiple Microsoft Edge profiles?")

**一键入口「用我的学校账号打开它」**。在用户指定的账号别名与网页当前身份之间做核对，报名或资料链接需要时提议切换。若页面不提供可靠身份信号，显示可供人工确认的账号提示。账号密码与会话凭据留在浏览器内。

### 45 上传时文件选择器跳到了错误目录 · 待对照

Firefox 用户在 Bugzilla 报告文件上传对话框不再记住上次目录，还有按网站记忆位置的问题。[Mozilla Bugzilla](<https://bugzilla.mozilla.org/show_bug.cgi?id=2077881> "2077881 - Firefox no longer remembers the last folder used for file uploads on Windows 11") · [Mozilla Bugzilla](<https://bugzilla.mozilla.org/show_bug.cgi?id=2077656> "2077656 - Last upload folder paths not being remembered in specific websites (all sharing the same upload folder path), then defaulting to the downloads folder after saving a file in there, in Firefox 157.0")

**一键入口「拿我刚导出的那份填这里」**。通过用户选定的任务和近期产物，预测需要的文件并给出封面预览。选择器记忆修复能解决固定目录问题，跨来源文件选择可作为交付预检的一环。

### 46 二维码在电脑屏幕上，又要掏手机 · 偏工具

PowerToys 有两个公开 issue 提议直接从屏幕或截图识别二维码。[GitHub Issue](<https://github.com/microsoft/PowerToys/issues/44662> "Add On-Screen QR Code Detection and Decoding Utility · Issue #44662 · microsoft/PowerToys · GitHub") · [GitHub Issue](<https://github.com/microsoft/PowerToys/issues/47611> "Automatically detect and scan QR codes from screenshots · Issue #47611 · microsoft/PowerToys · GitHub")

**一键入口「读一下这个码」**。确定性解码后展示文本、域名或内容类型，用户决定下一步。只有需要把识别结果联到当前设备配对或特定任务时，才有额外智能体价值。单做扫码优先级低。

### 47 下载页面上好几个按钮，不知道哪个是正经的 · 待对照

有用户问如何验证多个下载按钮里哪个才是真链接。这类页面上仅看按钮字样无法确认是否对应所需软件。[Reddit](<https://www.reddit.com/r/AskNetsec/comments/ugd7rb> "Is there a simple way to easily verify which download link on a site ( with multiple 'download buttons' ) is the correct one ?")

**一键入口「帮我找到这个软件的官方下载页」**。根据软件名、发布者、当前系统和需要的版本，列出官网候选及版本证据。首版只核对链接和发布方，不下载或运行文件。实测重点是虚假候选与官方来源无法确认时是否弃答。

### 48 Word 崩了，最近编辑到底存在哪 · 优先

有用户在编辑丢失后检查过自动恢复和临时文件仍然找不到。微软为正常自动恢复和未保存文件提供查找入口。[Reddit](<https://www.reddit.com/r/MicrosoftWord/comments/1xcojvc/help_lost_20_hours_of_word_edits_autorecovertemp/> "Help! lost 20 hours of Word edits - AutoRecover/Temp checks came up empty") · [Microsoft 官方帮助](<https://support.microsoft.com/en-gb/word/recover-your-word-files-and-documents> "Recover your Word files and documents | Microsoft Support") · [Reddit](<https://www.reddit.com/r/word/comments/1tzfk4k/please_help_lost_most_recent_version_of_a_document/> "Please help: lost most recent version of a document")

**一键入口「看看有没有上一次编辑的版本」**。按获准的本地恢复目录、历史版本与导出副本逐步找，并提示每个可打开候选的时间与来源。先复制候选供预览。没有候选时只告知检查过哪里，避免承诺恢复。

## 9. 性能、连接与软件排查

### 49 卡顿只出现一秒，打开任务管理器已经没了 · 优先

用户描述打开任务管理器时负载变化，或者来不及看清哪个进程占用 CPU。帖子中的现象本身不足以推断后台进程动机或根因。[Microsoft Q&A](<https://learn.microsoft.com/en-us/answers/questions/3914624/my-cpu-seems-to-spike-whenever-i-open-task-manager> "My cpu seems to spike whenever I open task manager or any other app and it seems to lower whenever i keep my task manager tab open - Microsoft Q&A") · [Reddit](<https://www.reddit.com/r/WindowsHelp/comments/15g48m4> "CPU usage high until Task Manager opens") · [Reddit](<https://www.reddit.com/r/techsupport/comments/1hdm4nw> "PC is doing something weird in the background. But when I open the Task Manager, the process stops and hides. I don't have enough time to read the program that is doing this. The big problem is that it's using 78-98% of CPU.")

**一键入口「帮我记一下刚才那次卡顿」**。使用短时采样保存卡顿前后的进程、磁盘和内存读数，给出有证据的解释与下一次对照。首版只读采样或处理输入样本。测能否找回早于打开诊断面板发生的事件。

### 50 突然掉帧的归因助手 · 优先

游戏用户报告周期性卡顿，并通过切网络环境发现表现有差别。现有 PresentMon、CapFrameX 能提供帧时间采集与分析。[Reddit](<https://www.reddit.com/r/techsupport/comments/1xis4jo/asus_laptop_heavy_stutters_every_5_seconds_in/> "ASUS Laptop: Heavy stutters every 5 seconds in games after Windows 11 clean install, ONLY when Wi-Fi is active (Ethernet/USB tethering are fine)") · [Reddit](<https://www.reddit.com/r/pcmasterrace/comments/1m01mut> "Frames dropping regularly while  gaming") · [Intel 文档](<https://game.intel.com/us/intel-presentmon/> "Intel® Arc™ Graphics - PresentMon | Intel Gaming Access") · [GitHub 项目](<https://github.com/CXWorld/CapFrameX> "GitHub - CXWorld/CapFrameX: Frametime capture and analysis tool · GitHub")

**一键入口「帮我看刚才一顿一顿的怎么回事」**。对齐帧时间、温度、GPU 功耗、进程负荷和网络活动，说明哪段证据支持哪些原因，再提出一个因果区分度高的对照。首版输入日志，区分 CPU、GPU 和非渲染类样本。这个方向适合愿意追问“到底为什么”的用户，覆盖面小于文件与打印。

### 51 游戏到底跑在哪张显卡上 · 偏工具

Windows 笔记本用户报告游戏对独显的使用与预期不一致。不同游戏、启动器和实际渲染进程可能让设置与观察结果错位。[Reddit](<https://www.reddit.com/r/Windows11/comments/1h0u94s> "Windows 11 can't force application to run on iGPU by change GPU preference in System>Display>Graphic>Custom setting for applications?") · [Reddit](<https://www.reddit.com/r/GamingLaptops/comments/1sifxs4/help_i_cant_get_my_laptop_to_use_the_dedicated_gpu/> "[HELP] I can't get my laptop to use the dedicated GPU.")

**一键入口「确认这个游戏有没有用独显」**。先识别真正渲染的子进程，再读取实际 GPU 引擎。确定性读数是主功能，智能体可用于把游戏名映射到非显见的进程并解释变化。作为卡顿助手子功能更合适。

### 52 网页能开，另一个软件却说没网 · 优先

用户报告浏览器可联网而其他应用失败，另有帖子描述 Windows 显示无 Internet，部分程序却仍正常。[Reddit](<https://www.reddit.com/r/techsupport/comments/1xqev8d/everything_cannot_connect_to_the_internet_except/> "Everything cannot connect to the internet except my browser") · [Microsoft Q&A](<https://learn.microsoft.com/en-us/answers/questions/6019263/networks-display-no-internet-secured-on-windows-10> "Networks display 'No Internet, Secured' on Windows 10 despite internet working for non-Microsoft programs such as browsers, but fails for Microsoft Programs - Microsoft Q&A") · [Reddit](<https://www.reddit.com/r/WindowsHelp/comments/1xcfzsk/windows_11_connected_to_wifi_but_almost/> "Windows 11 connected to Wi-Fi, but almost everything has no internet except Telegram — DNS requests time out")

**一键入口「帮我看为什么只有这个软件上不了网」**。比较用户授权的本机应用网络状态、官方服务可达性和已知系统设置，用只读结果区分本机与服务端候选。无需修改系统保护或进行外网探测。用模拟网络状态测排查路径是否少走弯路。

### 53 装了软件，另一个程序却说找不到它 · 待对照

Python 用户报告命令行找不到已安装程序，也有用户发现 `python` 与 `py -3` 指向不同版本。Python 官方指南列出了不同入口行为。[Reddit](<https://www.reddit.com/r/learnpython/comments/1mp042k/installed_python_on_friends_computer_that_has/> "installed python on friends computer that has win11. but when in CMD it does not see python?") · [Reddit](<https://www.reddit.com/r/learnprogramming/comments/1c5k8t0> "[Python] How come in the command line 'python' uses a different version from 'py -3'?") · [Python 文档](<https://docs.python.org/3/using/windows.html> "4. Using Python on Windows — Python 3.15.2 documentation")

**一键入口「为什么我装了，作业工具还是说没有」**。只读列出应用真正找到的运行文件、版本和已安装的候选，把差别翻译成清楚的下一步。稳定版本解析可规则化，跨终端、编辑器和应用配置才值得做智能体。

### 54 录好的自动操作遇到按钮改动就停了 · 待对照

Power Automate 社区和官方故障文档记录了找不到窗口或 UI 元素的错误。对小白来说，原来的步骤通常只会显示失败，很难知道下一步。[原帖](<https://community.powerplatform.com/forums/thread/details/?threadid=cfa08263-bd26-f111-8342-7c1e520d540b> "Power Platform Community Forum Thread Details") · [Microsoft Learn](<https://learn.microsoft.com/troubleshoot/power-platform/power-automate/desktop-flows/ui-automation/ui-automation-action-fails-errors> "Fix Failed to Get UI Element or Failed to Get Window Errors - Power Automate | Microsoft Learn") · [Microsoft Learn](<https://learn.microsoft.com/en-us/power-automate/desktop-flows/ui-elements> "Automate using UI elements - Power Automate | Microsoft Learn")

**一键入口「界面更新了，帮我把原来那一步接上」**。用用户确认的操作意图查找新版界面的同义控件，在安全测试页暂停并展示候选。验证找不到时能停下来、能解释更改且不会误点另一个动作。适合作为单场景后续能力，整套通用桌面自动化的范围过大。

## 现有方案已经做了什么

| 对照 | 已有能力 | 值得继续验证的空位 |
| --- | --- | --- |
| Windows Recall、Click to Do | Recall 支持回溯可见内容，Click to Do 对画面中的内容提供动作 | 用户主动标记短片段后，能否更快回到正确的未完成步骤，并解释依据。[Microsoft 官方帮助](<https://support.microsoft.com/en-us/windows/ai/ai-features/retrace-your-steps-with-recall?OCID=InsideTrack_Product_10780> "Retrace your steps with Recall | Microsoft Support") · [Microsoft 官方帮助](<https://support.microsoft.com/en-us/windows/ai/ai-features/click-to-do-in-recall-do-more-with-what-s-on-your-screen> "Click to Do in Recall: do more with what’s on your screen | Microsoft Support") |
| PowerToys Workspaces、FancyZones、Advanced Paste、File Locksmith | 启动程序和布局、排窗口、转换粘贴、查文件占用 | 做好目标确认、跨应用串联和验证后再判断是否有明显增益。[原帖](<https://enlightpixel.com/blog/powertoys-workspaces-windows-reboot-browser-tabs> "Restore Apps and Browser Tabs After Restart: macOS & Windows") · [Microsoft Learn](<https://learn.microsoft.com/en-us/windows/powertoys/fancyzones> "FancyZones Window Manager for Windows - PowerToys | Microsoft Learn") · [Microsoft Learn](<https://learn.microsoft.com/windows/powertoys/advanced-paste> "Advanced Paste Tool for Clipboard Management in PowerToys | Microsoft Learn") · [Microsoft Learn](<https://learn.microsoft.com/windows/powertoys/file-locksmith> "File Locksmith Utility for Windows - PowerToys | Microsoft Learn") |
| Everything、Word、OneDrive、Acrobat | 快速检索、已选文件对比、版本历史、PDF 差异 | 在不知道文件名、版本和来源的情况下，能否缩小候选并有依据地给出最符合用途的版本。[Everything 文档](<https://www.voidtools.com/en-us/support/everything/search_syntax/> "Search Syntax - voidtools") · [Microsoft 官方帮助](<https://support.microsoft.com/en-us/word/compare-and-merge-two-versions-of-a-document> "Compare and merge two versions of a document | Microsoft Support") · [Microsoft 官方帮助](<https://support.microsoft.com/en-us/onedrive/restore-a-previous-version-of-a-file-stored-in-onedrive> "Restore a previous version of a file stored in OneDrive | Microsoft Support") · [Adobe 文档](<https://helpx.adobe.com/acrobat/using/compare-documents.html?as_campaign=prodesigntools&as_camptype=&as_channel=affiliate&as_source=partnerize&clickref=&mv=affiliate&mv2=pz> "Compare two versions of a PDF file in Adobe Acrobat") |
| Canvas、Turnitin、PDF 工具 | 上传、提交状态、部分流程可预览和确认，PDF 工具支持文件转换 | 对多个入口的自由文本要求、错课程、同名旧版和缺附件给出具体解释。[Canvas 文档](<https://community.instructure.com/en/instructure/kb/articles/661226-how-do-i-know-when-my-assignment-has-been-submitted> "How do I know when my assignment has been submitted? - Instructure Community") · [Canvas 文档](<https://community.instructure.com/en/en/kb/articles/661219-how-do-i-upload-a-file-as-an-assignment-submission-in-canvas> "How do I upload a file as an assignment submission in Canvas? - Instructure Community") · [Turnitin 文档](<https://guides.turnitin.com/hc/en-us/articles/22049882775821-Submitting-to-a-Standard-assignment> "Submitting to a Standard assignment – Turnitin Guides") |
| Windows 音频疑难解答、Teams 试音、SoundSwitch | 音频排查、单应用测试、设备切换 | 把目标连到系统和应用状态，告诉用户是“麦克风物理没输入”还是“这个会议使用了别的输入”。[Microsoft 官方帮助](<https://support.microsoft.com/en-us/windows/hardware/audio/fix-sound-or-audio-problems-in-windows> "Fix sound or audio problems in Windows | Microsoft Support") · [Microsoft 官方帮助](<https://support.microsoft.com/en-gb/teams/meetings/my-microphone-isn-t-working-in-microsoft-teams> "My microphone isn't working in Microsoft Teams | Microsoft Support") · [SoundSwitch 文档](<https://soundswitch.aaflalo.me/usage/profiles> "Profiles | SoundSwitch") |
| Power Automate Desktop、Copilot Studio 计算机操作 | 桌面动作、UI 元素选择和推断式操作都有成熟对照 | 以一个固定用途追求可重复完成、准确解释和失败时适当停止。[Microsoft Learn](<https://learn.microsoft.com/en-us/power-automate/desktop-flows/ui-elements> "Automate using UI elements - Power Automate | Microsoft Learn") · [Microsoft Learn](<https://learn.microsoft.com/en-us/microsoft-copilot-studio/computer-use> "Automate web and desktop apps with computer use - Microsoft Copilot Studio | Microsoft Learn") |

## 最先验证的三种用户任务

这三种任务分别覆盖交付、故障和找回。各选一个，先看真实用户能不能独立完成。此设计可随着用户最终选题取舍。

| 同一任务用三种做法 | 样本和观察点 | 首轮交付边界 |
| --- | --- | --- |
| 检查作业文件。原生上传、自定义规则检查、智能体 | 准备有明确答案的不同课程任务和文档，混入合格件、故意命名正确的旧版、漏页和超限件。记录误通过、误拒绝、任务时间 | 页面规则与文件由用户主动导入。只生成预检和新副本，由用户自己提交 |
| 打印。原生排查指南、固定决策树、智能体 | 复用同一句“打印不出来”，分别做错设备、暂停队列、实体缺纸、无权限和不可观察的故障，记录能否选择真正可执行的下一步 | 先做只读诊断。明确队列可见和纸张实际输出各自能否验证 |
| 找文件。原生最近文件及搜索、固定检索、智能体 | 用下载、云端占位、同名多版本三个情境，记录找到正确文件的比例、证据是否能打开、错认版本和文件触达范围 | 仅检索用户明确授权的目录，原件保留，结果支持人工打开核实 |

低熟练度用户的指导界面可用一个主按钮、一个简短追问和一个结果卡。调研资料也将无法独立完成数字服务视为需要观察的真实任务，可用协助测试了解用户卡在哪一步。用户访谈和测试应覆盖日常遇到这些任务的人。[GOV.UK](<https://www.gov.uk/service-manual/user-research/understanding-users-who-dont-use-digital-services> "Understanding users who do not use digital services - Service Manual - GOV.UK") · [GOV.UK](<https://www.gov.uk/service-manual/helping-people-to-use-your-service/designing-assisted-digital> "Designing assisted digital support - Service Manual - GOV.UK")

如果选项定下来，AgentArts 可以在用户意图、任务拆解、证据收集、有限追问和结果确认上承担核心过程。哈希、大小、页码、设备枚举等检查保留为确定性工具。页面和文件权限以项目真实支持能力为准，缺少证据时输出待确认。本次只记录选题及测试设计。

## 来源与限制

调研执行了 103 组主题检索，报告附 144 个不同的来源链接。公开搜索覆盖 Reddit、Microsoft Q&A、Microsoft Community Hub、GitHub Issues、Mozilla Bugzilla / Connect、Adobe 和 Zoom 社区、V2EX 以及高校和产品帮助页。优先保留可追溯到原反馈的帖子。表中的现有产品能力来自官方帮助或项目文档。部分社区帖子可读到搜索索引中的原帖标题及摘要，完整页面访问受限。逐项附链接便于复核。相近的帖子和答复只用于理解症状，无法用这些公开样本估算市场规模、受影响人数或问题频率。所有原型和验收方法均为本次提出的待验证设计。
