# EA SPORTS FC 27（PC）功能手册

> **核验**：2026-12-10。PC 当前年度版为 **EA SPORTS FC 27**；EA 官方确认 2026-11-26 Title Update v1.3.0 已上线。版本和模式以 EA app/Steam 当前客户端为准。[v1.3.0 更新说明](https://www.ea.com/games/ea-sports-fc/fc-27/news/fc27-title-update-v1-3-0)｜[官方模式指南](https://careers.ea.com/games/ea-sports-fc/fc-27/guide-hub)｜[PC 键鼠控制](https://help.ea.com/en/articles/ea-sports-fc/mouse-keyboard/)。章节：`fc.overview`、`fc.ui`、`fc.modes`、`fc.match_tactics`、`fc.controls_settings`、`fc.player_needs`、`fc.ai_policy`。

## [fc.overview] 产品范围

本手册只覆盖 FC 27 PC 版的足球比赛、模式、设置与诊断，不讨论球员背景故事。常见模式包括 Kick Off 快速比赛、Manager/Player Career、Football Ultimate Team（FUT）、Clubs、The Grounds/Rush 等；The Grounds/Clubs 的可用平台和模式内容以发行说明为准。FUT 涉及阵容、球员卡、目标和在线赛事，职业生涯偏单人球队管理/球员成长。不要把旧 FIFA/FC 版本菜单或规则直接套入本版。

## [fc.ui] HUD 与窗口状态

比赛 HUD 可见比分、比赛时间、雷达/小地图、控球球员、体力/状态、头顶球员标识、战术提示和比赛事件；半场/暂停菜单通常可调阵型、战术、替补与镜头。选人和赛前界面展示阵容、位置/角色、战术或目标。解读截图前确认比赛模式、半场/分钟、控制球员和当前窗口是否获得焦点。PC v1.3.0 专门修复了自定义窗口尺寸保存/启动异常，以及 Steam Input 关闭时模拟键盘的菜单提示错误，因此窗口化、键盘/手柄图标异常应先核对补丁与输入设备，不能从提示图标推断实际控制器。

## [fc.modes] 比赛与进度

比赛由进攻组织、防守、定位球、换人和比赛状态判断构成。经理生涯需同时处理阵容角色、训练、转会/租借、球员士气与预算；球员生涯围绕位置、训练和能力发展；FUT 目标、阵容限制、赛季奖励和赛事轮换则具有在线时效性。The Grounds 包含小场地/街头与 Rush 类型玩法；人数、规则和匹配可能随活动更新。问答前先确认具体模式，否则“阵型”“升级”“目标”可能指完全不同的系统。

## [fc.match_tactics] 战术建议规则

建议阵型、球员角色、进攻/防守风格或难度前，先询问模式、球队、对手风格、比赛时间、用户擅长控球还是反击，以及希望解决的问题（防守切人、跑位、压迫、终结或保领先）。把建议拆成一两项可验证调整，说明可能副作用。不要宣称某阵型必胜或提供未经证实的 FUT 市场价格。球员能力、战术效果、在线平衡与可用内容会由 Title Update/Live Tuning 改变，精确值查 EA 最新 Pitch Notes。

## [fc.controls_settings] 输入、画面与覆盖层

官方 EA Help 提供 PC 键鼠控制表；游戏亦支持自定义控制布局、不同助攻等级、镜头、振动、音量、画质和比赛滑块。使用手柄时先确认游戏提示与实际按键映射一致；使用键鼠或 Steam Input 时确认 EA app/Steam 输入层、窗口焦点和覆盖层没有改变输入设备判定。遇到误传、误切球员或抢断失败，先识别是键位、助攻设置、镜头判断还是球员动作，不要立即重置全部配置。修复/调节前记录原值；支持辅助控制时按用户需求逐项打开。

## [fc.player_needs] 玩家问题案例

EA 官方 2026 年 12 月 Gameplay Q&A 汇总中，玩家问到阵型/球员调整为何保存失败、手动防守切换球员为何选错、队友跑位和 AI 拦截如何运作；EA 对部分问题说明仍在调查。[官方 EA Forums 问答](https://forums.ea.com/blog/ea-sports-fc-game-info-hub-en/fc-27---gameplay-developer-qa-recap---december/13908167)。新玩家也会问如何学控制、选阵型和防守。[玩家入门提问](https://www.reddit.com/r/FC_27/comments/1ygmp5d/completely_new_to_fc_27_any_beginner_tips/)仅代表该用户。助手适合做：截图识别比分/阵型/菜单、按步骤解释控球与切人、检查战术是否保存、根据目标提出小范围设置/战术更改，并区分已知故障与个人操作判断。

## [fc.ai_policy] 按需读取与更新

菜单/截图读 `fc.ui`；模式问题读 `fc.modes`；比赛决策读 `fc.match_tactics`；键位/窗口读 `fc.controls_settings`。先获取 PC/控制器、模式、更新版本和比赛情境。截图可见事实、战术推断、在线实时数据分开写。每次 EA Title Update、Live Tuning、菜单重排或输入修复后更新；不要使用旧赛季 FUT 规则或未经官方核验的球员/卡价。

## 截图诊断配方

问“为什么防不住”时，优先请用户提供暂停后的全场画面和 Settings > Controls > Controller Settings 截图，注明比赛模式、比赛分钟、控制器/键鼠、当前防守球员及使用的切人方式。先看防守阵型是否被拉散、球员是否处于转身/回追动画、队友是否压上，再对照切人设定；不要因一张丢球截图直接判断是输入延迟。若怀疑切换错误，请保存一段包含丢球前数秒的录像，标出按键发生时刻和目标球员，再比较“方向输入、辅助切换或手动切换”三种情况。每次只改一项，打两场相同模式验证。

问“阵型总保存失败”时，先区分赛前阵容、战术方案、比赛内快速战术和生涯存档；让用户分别截图当前模式、阵型编辑页和退出后重新进入的状态。确认实际保存按钮及活动阵容后再判断是否是已知故障。更新公告 v1.3.0 提及窗口尺寸与 Steam Input 菜单提示的修复；补丁后如果输入图标仍异常，核对 Steam Input 是否开启、启动平台及控制器在游戏启动前是否连接，不要仅凭键位图标断定游戏不识别手柄。[EA FC 27 更新列表](https://www.ea.com/games/ea-sports-fc/fc-27/news)持续更新 Title Update 和赛季内容。

玩家只想提高易读性或适应操作时，可以从 Learn to Play 的训练中心、技能训练和练习场开始；无障碍设置还包括高对比度比赛画面与部分控制重映射。[EA 官方无障碍资源](https://www.ea.com/games/ea-sports-fc/fc-27/accessibility)。给设置建议时列出“原值、建议值、目标、回退方法”，例如高对比度只用于改善球员/足球识别，不能宣称会提升球员属性或判定窗口。诊断输入问题所需的最低证据为设置页、设备连接方式、游戏窗口模式和发生问题的具体动作；FUT 在线目标、球员卡与市场信息另行核实日期。
